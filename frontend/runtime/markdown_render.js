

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
