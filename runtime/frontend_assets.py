"""Assemble a small set of frontend files without changing browser behavior.

The HTML still requests /app.js. This compatibility loader combines the
feature files in exactly the same order as the previous working frontend.
"""
from pathlib import Path
import json


def build_frontend_script(root: Path) -> str:
    """Return the browser JavaScript using the existing initialization order."""
    folder = root / "frontend" / "runtime"

    def read(name):
        return (folder / name).read_text(encoding="utf-8")

    script = (root / "frontend" / "app.js").read_text(encoding="utf-8")
    script = script.replace("Automatically corrected: ", "Spelling corrected: ", 1)
    script = script.replace(" (uncheck to use original) ", " (uncheck to restore original) ", 1)
    assert "new ChatApp();" in script
    script = script.replace("new ChatApp();", read("chat_extensions.js"))
    script = read("vendor.js") + "\n" + script

    # The layout CSS and JS files each contain two earlier components.
    # Restore their boundaries so the generated browser code is unchanged.
    layout = read("layout.js")
    js_marker = "})();\n\n\n(function () {"
    if layout.count(js_marker) != 1:
        raise ValueError("Expected two layout initializers")
    first, second = layout.split(js_marker, 1)
    responsive_js = first + "})();\n"
    comparison_js = "\n\n(function () {" + second

    styles = read("layout.css")
    css_marker = "\n    \n        #chat .askly-compare {"
    if styles.count(css_marker) != 1:
        raise ValueError("Expected two CSS sections")
    responsive_css, tail = styles.split(css_marker, 1)
    # The first newline and four spaces belonged to responsive.css.
    responsive_css += "\n    "
    comparison_css = "\n        #chat .askly-compare {" + tail

    for component, stylesheet in (
        (responsive_js, responsive_css),
        (comparison_js, comparison_css),
    ):
        script += component.replace("__ASKLY_CSS__", json.dumps(stylesheet), 1)

    # Progress must run before the Markdown handlers, then spelling control.
    interactions = read("interaction.js")
    spelling_marker = "\n// ASKLY_VISIBLE_SPELLING_V3"
    if interactions.count(spelling_marker) != 1:
        raise ValueError("Expected spelling control section")
    progress, spelling = interactions.split(spelling_marker, 1)
    script += progress
    script += read("formatting.js")
    script += spelling_marker + spelling

    script = script.replace(
        "head('Prompt Optimization',optimized)",
        "head(Number(data.timings_ms?.optimization) === 0 ? 'Prompt Optimization - Skipped (Natural response)' : 'Prompt Optimization',optimized)"
    )
    script = script.replace("Combined bytes (text packet)", "Combined bytes")
    return script + read("final_metrics.js")
