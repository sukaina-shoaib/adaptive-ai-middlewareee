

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


// ASKLY_DIRECT_MARKDOWN_V2

(() => {

    const previous = ChatApp.prototype.handle;

    ChatApp.prototype.handle = function(data) {

        const result = previous.call(this, data);

        if (
            data.status !== "completed" &&
            data.status !== "partial"
        ) {
            return result;
        }

        async function format() {

            if (!window.marked || !window.DOMPurify) {

                console.error(
                    "Markdown libraries unavailable",
                    {
                        marked: !!window.marked,
                        purify: !!window.DOMPurify
                    }
                );

                return;
            }

            document.querySelectorAll(
                "#chat .askly-answer-body"
            ).forEach(body => {

                const raw = body.textContent;

                if (!raw.trim()) return;

                if (body.querySelector(
                    "h1,h2,h3,h4,strong,ul,ol,table,pre"
                )) return;

                if (!/(^#{1,6}\s|\*\*|```|^-\s)/m.test(raw)) {
                    return;
                }

                body.innerHTML = DOMPurify.sanitize(
                    marked.parse(raw, {
                        gfm: true,
                        breaks: false
                    })
                );

                console.log("ASKLY_MARKDOWN_RENDERED");
            });
        }

        format();

        return result;
    };

})();
