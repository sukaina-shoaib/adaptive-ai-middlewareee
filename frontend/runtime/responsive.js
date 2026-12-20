

(function () {
    const style = document.createElement("style");

    style.id = "askly-responsive-fix";

    style.textContent = `
        * {
            box-sizing: border-box;
        }

        main, #chat, #composer {
            min-width: 0 !important;
            max-width: 100% !important;
        }

        #chat {
            overflow-x: hidden !important;
        }

        #chat .askly-compare {
            display: grid !important;
            grid-template-columns:
                repeat(2, minmax(0, 1fr)) !important;
            width: 100% !important;
            max-width: 100% !important;
            min-width: 0 !important;
            gap: 16px;
            overflow: visible !important;
            scroll-snap-type: none !important;
            container-type: inline-size;
        }

        #chat .askly-compare .askly-panel {
            width: 100% !important;
            min-width: 0 !important;
            max-width: 100% !important;
            padding: 16px;
        }

        .askly-answer-body {
            min-width: 0 !important;
            max-width: 100% !important;
            overflow-wrap: anywhere !important;
            word-break: normal !important;
            font-size: 14px;
            line-height: 1.75;
            white-space: normal;
        }

        .askly-answer-body p,
        .askly-answer-body li,
        .askly-answer-body blockquote {
            max-width: 100%;
            overflow-wrap: anywhere;
        }

        .askly-answer-body pre,
        .askly-table-wrap,
        .katex-display {
            max-width: 100%;
            overflow-x: auto;
        }

        .askly-answer-body img {
            max-width: 100%;
            height: auto;
        }

        .askly-answer-body blockquote {
            margin: 12px 0;
            padding: 10px 12px;
            color: var(--ink);
        }

        @media (max-width: 1050px) {
            #chat .askly-compare {
                grid-template-columns: 1fr !important;
            }
        }

        @media (max-width: 600px) {
            #chat .askly-compare .askly-panel {
                padding: 12px;
            }

            .askly-answer-body {
                font-size: 14px;
            }
        }
    `;

    document.head.appendChild(style);

    const base =
        "https://cdn.jsdelivr.net/npm/katex@0.16.22/dist/";

    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = base + "katex.min.css";
    document.head.appendChild(css);

    function loadScript(url) {
        return new Promise((resolve, reject) => {
            const script = document.createElement("script");
            script.src = url;
            script.onload = resolve;
            script.onerror = reject;
            document.head.appendChild(script);
        });
    }

    function renderMath() {
        if (!window.renderMathInElement) return;

        document.querySelectorAll(
            ".askly-answer-body"
        ).forEach(answer => {
            if (answer.dataset.mathRendered) return;

            window.renderMathInElement(answer, {
                delimiters: [
                    {left: "$$", right: "$$", display: true},
                    {left: "\\[", right: "\\]", display: true},
                    {left: "\\(", right: "\\)", display: false},
                    {left: "$", right: "$", display: false}
                ],
                ignoredTags: [
                    "script", "noscript", "style",
                    "textarea", "pre", "code"
                ],
                throwOnError: false,
                trust: false
            });

            answer.dataset.mathRendered = "1";
        });
    }

    loadScript(base + "katex.min.js")
        .then(() =>
            loadScript(base + "contrib/auto-render.min.js")
        )
        .then(() => {
            renderMath();

            let pending = false;

            const observer = new MutationObserver(() => {
                if (pending) return;

                pending = true;

                requestAnimationFrame(() => {
                    pending = false;
                    renderMath();
                });
            });

            observer.observe(document.body, {
                childList: true,
                subtree: true
            });
        })
        .catch(error => {
            console.warn("Math rendering unavailable", error);
        });
})();
