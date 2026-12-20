"""Assemble the browser script in its original execution order."""
from pathlib import Path
import json


def build_frontend_script(root: Path) -> str:
    """Keep the existing frontend behavior while loading readable JS files."""
    folder = root / "frontend" / "runtime"

    def read(name):
        return (folder / name).read_text(encoding="utf-8")

    script = (root / "frontend" / "app.js").read_text(encoding="utf-8")
    script = script.replace("Automatically corrected: ", "Spelling corrected: ", 1)
    script = script.replace(" (uncheck to use original) ", " (uncheck to restore original) ", 1)
    assert "new ChatApp();" in script
    script = script.replace("new ChatApp();", read("chat_extensions.js"))
    script = read("vendor.js") + "\n" + script
    for name in (
        "responsive.js", "comparison_layout.js", "pipeline_progress.js",
        "markdown_fallback.js", "markdown_render.js", "spelling_control.js",
    ):
        component = read(name)
        # Keep the original style insertion order while editing CSS separately.
        if name in ("responsive.js", "comparison_layout.js"):
            css = read(name.replace(".js", ".css"))
            component = component.replace("__ASKLY_CSS__", json.dumps(css), 1)
        script += component
    script = script.replace(
        "head('Prompt Optimization',optimized)",
        "head(Number(data.timings_ms?.optimization) === 0 ? 'Prompt Optimization - Skipped (Natural response)' : 'Prompt Optimization',optimized)"
    )
    script = script.replace("Combined bytes (text packet)", "Combined bytes")
    return script + read("final_metrics.js")
