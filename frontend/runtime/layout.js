

(function () {
    const style = document.createElement("style");

    style.id = "askly-responsive-fix";

    // CSS is loaded by frontend_assets.py in the original cascade order.
    style.textContent = __ASKLY_CSS__;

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


(function () {
    const style = document.createElement("style");

    // CSS is loaded by frontend_assets.py in the original cascade order.
    style.textContent = __ASKLY_CSS__;

    document.head.appendChild(style);
})();
