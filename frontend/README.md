# Askly frontend

Askly uses plain HTML, CSS and JavaScript. No React, npm, or frontend build
tool is required.

## Where to edit

| File | Purpose |
| --- | --- |
| `index.html` | The page, sidebar and chat form. |
| `style.css` | Main design and colors. |
| `api.js` | Requests to the backend. |
| `app.js` | Main chat state and user interactions. |
| `runtime/chat_extensions.js` | Chat response behavior. |
| `runtime/interaction.js` | Live progress and spelling controls. |
| `runtime/formatting.js` | Markdown rendering and fallback. |
| `runtime/final_metrics.js` | Compression measurements. |
| `runtime/layout.css` | Responsive and comparison layout. |
| `runtime/layout.js` | Layout initialization and math rendering. |
| `runtime/vendor.js` | Bundled external library; do not edit manually. |

## How it runs

1. The browser opens `index.html` and loads `style.css` and `api.js`.
2. The browser loads `/app.js` from the current Python gateway.
3. The loader `runtime/frontend_assets.py` assembles the source files in the
   original order, including both CSS sections in `layout.css`.
4. The frontend communicates with the existing Askly APIs.

When editing the frontend, restart the gateway and refresh your browser.
The loader stays in place for compatibility with the working application.
