

// ASKLY_LIVE_FRONTEND_V1

(() => {

    const originalConfirm = AsklyAPI.prototype.confirm;

    AsklyAPI.prototype.confirm = async function(...args) {

        const requestId = args[0];
        const chat = document.getElementById("chat");

        if (!chat) {
            return originalConfirm.apply(this, args);
        }

        const panel = document.createElement("section");

        panel.className = "askly-panel";
        panel.id = "live-" + requestId;

        chat.appendChild(panel);

        let running = true;

        function addSection(title, content) {

            const section = document.createElement("div");
            section.style.marginBottom = "16px";

            const heading = document.createElement("h3");
            heading.className = "askly-panel-title";
            heading.textContent = title;

            const body = document.createElement("pre");
            body.className = "askly-prompt-text";
            body.textContent = content;

            section.append(heading, body);
            panel.appendChild(section);
        }

        addSection(
            "Prompt Engineering",
            "Optimizing your prompt..."
        );

        async function poll() {

            while (running) {

                try {

                    const response = await fetch(
                        "/api/runtime/progress/" +
                        encodeURIComponent(requestId),
                        {
                            cache: "no-store"
                        }
                    );

                    if (response.ok) {

                        const data = await response.json();

                        if (running && data.stage) {

                            panel.replaceChildren();

                            if (data.optimized) {

                                addSection(
                                    "Prompt Optimization",
                                    data.optimized.join("\n\n")
                                );
                            }

                            if (data.metrics) {

                                const metrics = data.metrics;

                                const sum = key => metrics.reduce(
                                    (n, m) => n + Number(m[key] || 0),
                                    0
                                );

                                const before = sum("before");
                                const after = sum("after");

                                const reduction = before
                                    ? ((before-after)*100/before).toFixed(2)
                                    : "0.00";

                                addSection(
                                    "Token Compression (SDTC)",
                                    "Combined tokens: " +
                                    before + " → " + after +
                                    "\nReduction: " + reduction + "%" +
                                    "\nPrompt tokens: " +
                                    sum("prompt_before") + " → " +
                                    sum("prompt_after") +
                                    "\nDocument tokens: " +
                                    sum("document_before") + " → " +
                                    sum("document_after") +
                                    "\nCombined bytes: " +
                                    sum("before_bytes") + " → " +
                                    sum("after_bytes")
                                );

                                addSection(
                                    "Compressed prompt",
                                    (data.compressed || []).join("\n\n")
                                );
                            }

                            if (data.routes) {

                                const routes = data.routes.map(item => {

                                    let name = item.route.provider +
                                        " / " + item.route.model;

                                    if (item.route.image_route) {

                                        name += " → " +
                                            item.route.image_route.provider +
                                            " / " +
                                            item.route.image_route.model;
                                    }

                                    return item.unit + ": " + name;
                                });

                                addSection(
                                    "Model Routing",
                                    routes.join("\n")
                                );
                            }

                            addSection(
                                "Current status",
                                data.stage
                            );
                        }
                    }

                } catch (error) {
                    console.debug("Progress update:", error.message);
                }

                await new Promise(
                    resolve => setTimeout(resolve, 500)
                );
            }
        }

        poll();

        try {

            return await originalConfirm.apply(this, args);

        } finally {

            running = false;
            panel.remove();
        }
    };

})();

// ASKLY_VISIBLE_SPELLING_V3

(() => {

    function improveSpellingControl() {

        document.querySelectorAll(
            '#chat label'
        ).forEach(label => {

            if (!label.textContent.includes(
                'Suggested spelling correction:'
            )) return;

            const check = label.querySelector(
                'input[type="checkbox"]'
            );

            if (!check) return;

            label.style.display = 'flex';
            label.style.alignItems = 'center';
            label.style.gap = '12px';
            label.style.padding = '14px';
            label.style.cursor = 'pointer';
            label.style.border = '1px solid #999';
            label.style.borderRadius = '8px';

            check.style.appearance = 'auto';
            check.style.width = '20px';
            check.style.height = '20px';
            check.style.opacity = '1';
            check.style.position = 'static';
            check.style.flexShrink = '0';

            if (label.dataset.spellingReady) return;

            label.dataset.spellingReady = '1';

            check.addEventListener('change', () => {

                console.log(
                    'ASKLY_SPELLING_ACCEPTED:',
                    check.checked
                );

                label.style.borderColor =
                    check.checked ? '#22863a' : '#999';

            });

        });
    }

    new MutationObserver(
        improveSpellingControl
    ).observe(document.getElementById('chat'), {
        childList: true,
        subtree: true
    });

    improveSpellingControl();

})();
