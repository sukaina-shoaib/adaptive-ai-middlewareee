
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

                    route = unit["route"]

                    if route.get("execution") == "sequential":

                        # Step 1: Generate the explanation
                        text_output = await self.adapters.generate(
                            route,
                            prompt + (
                                "\nProduce the requested written content first. "
                                "The visual will be generated separately. "
                                "After the complete written answer, append "
                                "a concise visual description of at most "
                                "1200 characters between "
                                "[VISUAL_PROMPT] and [/VISUAL_PROMPT]. "
                                "Describe the important concepts, visual "
                                "relationships, labels and layout. "
                                "Do not copy full programming code into "
                                "the visual description."
                            ),
                            images=unit.get("input_images", [])
                        )

                        explanation = text_output.get("text", "")

                        if not explanation.strip():
                            raise ValueError("Text generation returned empty output")

                        # Step 2: Generate the related image
                        image_prompt = (
                            "Create a visual illustration matching the request "
                            "and the generated content below. "
                            "Keep the illustration relevant and accurate."
                            "\n\nRequest:\n" + prompt +
                            "\n\nGenerated content:\n" + explanation
                        )

                        import re

                        visual_match = re.search(
                            r"\[VISUAL_PROMPT\](.*?)\[/VISUAL_PROMPT\]",
                            explanation,
                            flags=re.DOTALL
                        )

                        if visual_match:

                            image_prompt = visual_match.group(1).strip()

                            explanation = (
                                explanation[:visual_match.start()]
                                + explanation[visual_match.end():]
                            ).strip()

                            text_output["text"] = explanation

                        else:

                            image_prompt = (
                                "Create a clear visual illustration of "
                                "the following request:\n"
                                + prompt
                                + "\nRelevant content:\n"
                                + explanation
                            )

                        # Enforce Cloudflare provider limit
                        if len(image_prompt) > 2048:

                            shortened = image_prompt[:2000]

                            if " " in shortened:
                                shortened = shortened.rsplit(" ", 1)[0]

                            image_prompt = shortened

                        print(
                            "ASKLY_IMAGE_PROMPT_LENGTH:",
                            len(image_prompt),
                            flush=True
                        )

                        image_output = await self.adapters.generate(
                            route["image_route"],
                            image_prompt
                        )

                        if not image_output.get("image_base64"):
                            raise ValueError("Image generation returned empty output")

                        # Step 3: Combine both outputs
                        output = {
                            **text_output,
                            "image_base64": image_output["image_base64"],
                            "image_usage": image_output.get("usage", {}),
                            "image_model": image_output.get("actual_model"),
                            "execution": "sequential"
                        }

                        print(
                            "ASKLY_MIXED_GROUP_COMPLETED:",
                            uid,
                            flush=True
                        )

                    else:

                        output = await self.adapters.generate(
                            route,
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

                if isinstance(error, httpx.HTTPStatusError):

                    print(
                        "ASKLY_PROVIDER_ERROR:",
                        error.request.url.host,
                        error.response.status_code,
                        error.response.text[:2000],
                        flush=True
                    )

                else:

                    print(
                        "ASKLY_DISPATCH_ERROR:",
                        type(error).__name__,
                        str(error),
                        flush=True
                    )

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
