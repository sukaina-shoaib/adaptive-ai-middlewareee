# Askly frontend

The browser interface uses plain HTML, CSS and JavaScript.

- index.html: page structure, sidebar, chat and composer.
- style.css: main visual styles.
- api.js: requests to the backend.
- app.js: base chat application.
- runtime/chat_extensions.js: active chat and response behavior.
- runtime/responsive.css and comparison_layout.css: layout overrides.
- runtime/responsive.js: math rendering and responsive style installation.
- runtime/comparison_layout.js: installs comparison styles.
- runtime/pipeline_progress.js: live pipeline progress.
- runtime/final_metrics.js: compression measurements.
- runtime/markdown_render.js and markdown_fallback.js: response formatting.
- runtime/spelling_control.js: spelling controls.
- runtime/vendor.js: bundled third-party code; do not edit manually.

The gateway serves the assembled JavaScript at the existing URL. The loader in
runtime/frontend_assets.py combines the files in their original order. CSS
overrides are inserted in the same order as before to preserve the interface.
Restart the gateway after editing these files.
