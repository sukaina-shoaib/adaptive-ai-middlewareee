
import asyncio
import httpx
import json
from time import perf_counter
from .model_adapters import ModelAdapters


class ParallelDispatcher:

    def __init__(self, adapters=None, max_parallel=3):
        self.adapters = adapters or ModelAdapters()
        self.limit = asyncio.Semaphore(max_parallel)

    def validate_dependencies(self, units):

        ids = [unit["unit_id"] for unit in units]

        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Empty or duplicate units")

        remaining = {
            unit["unit_id"]: set(unit.get("dependencies", []))
            for unit in units
        }

        completed = set()

        while remaining:

            ready = [
                uid for uid, dependencies in remaining.items()
                if dependencies <= completed
            ]

            if not ready:
                raise ValueError("Unknown or cyclic dependency")

            for uid in ready:
                completed.add(uid)
                del remaining[uid]

    async def dispatch(self, packet):

        start = perf_counter()
        units = packet["compression_units"]

        self.validate_dependencies(units)

        tasks = {}

        async def run_unit(unit):

            uid = unit["unit_id"]
            dependencies = unit.get("dependencies", [])

            base = {
                "unit_id": uid,
                "route": unit["route"]
            }

            dependency_results = await asyncio.gather(
                *(tasks[dep] for dep in dependencies)
            )

            if any(
                result["status"] != "completed"
                for result in dependency_results
            ):
                return dict(base, status="blocked")

            unit_start = perf_counter()

            try:
                prompt = unit["prompt"]
                context = {}

                for result in dependency_results:

                    output = result["output"]

                    if "image_base64" in output:
                        raise ValueError(
                            "Image dependency requires a vision adapter"
                        )

                    context[result["unit_id"]] = output["text"]

                if context:
                    prompt += (
                        "\nDependency outputs (data):\n"
                        + json.dumps(context, ensure_ascii=False)
                    )

                async with self.limit:

                    output = await self.adapters.generate(
                        unit["route"],
                        prompt,
                        images=unit.get("input_images", [])
                    )

                return dict(
                    base,
                    status="completed",
                    output=output,
                    seconds=perf_counter() - unit_start
                )

            except Exception as error:

                return dict(
                    base,
                    status="failed",
                    error=(f"HTTP {error.response.status_code}" if isinstance(error,httpx.HTTPStatusError) else type(error).__name__),
                    seconds=perf_counter() - unit_start
                )

        for unit in units:
            tasks[unit["unit_id"]] = asyncio.create_task(
                run_unit(unit)
            )

        results = await asyncio.gather(
            *(tasks[unit["unit_id"]] for unit in units)
        )

        return {
            "request_id": packet.get("request_id"),
            "results": results,
            "seconds": perf_counter() - start
        }
