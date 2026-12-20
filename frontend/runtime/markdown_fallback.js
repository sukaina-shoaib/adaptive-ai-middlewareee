

// ASKLY_MARKDOWN_RENDER_FIX

(() => {

    function renderAnswers() {

        if (!window.marked || !window.DOMPurify) {
            return;
        }

        document.querySelectorAll(
            "#chat .askly-answer-body"
        ).forEach(body => {

            if (body.dataset.formatted === "true") {
                return;
            }

            // Do not re-render already formatted answers.
            if (body.querySelector(
                "h1,h2,h3,h4,p,strong,ul,ol,pre,table"
            )) {
                return;
            }

            const raw = body.textContent;

            if (!raw.trim()) return;

            const html = window.marked.parse(raw, {
                gfm: true,
                breaks: false
            });

            body.innerHTML = window.DOMPurify.sanitize(html);

            body.dataset.formatted = "true";
        });
    }

    async function loadScript(url) {

        return new Promise((resolve, reject) => {

            const script = document.createElement("script");

            script.src = url;
            script.onload = resolve;
            script.onerror = reject;

            document.head.appendChild(script);
        });
    }

    async function initialize() {

        try {

            if (!window.marked) {

                await loadScript(
                    "https://cdn.jsdelivr.net/npm/marked@15.0.12/marked.min.js"
                );
            }

            if (!window.DOMPurify) {

                await loadScript(
                    "https://cdn.jsdelivr.net/npm/dompurify@3.3.0/dist/purify.min.js"
                );
            }

            renderAnswers();

            const observer = new MutationObserver(
                renderAnswers
            );

            observer.observe(
                document.getElementById("chat"),
                {
                    childList: true,
                    subtree: true,
                    characterData: true
                }
            );

        } catch (error) {

            console.error(
                "Markdown rendering failed:",
                error
            );
        }
    }

    initialize();

})();
