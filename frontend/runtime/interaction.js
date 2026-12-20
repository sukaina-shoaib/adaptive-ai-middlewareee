// Live progress display. Final styled results are rendered elsewhere.
// Never show full optimized/compressed prompts: they can contain document data.
(() => {
    const originalConfirm = AsklyAPI.prototype.confirm;

    AsklyAPI.prototype.confirm = async function (...args) {
        const requestId = args[0];
        const chat = document.getElementById("chat");
        if (!chat) return originalConfirm.apply(this, args);

        // Temporary progress card; the final result replaces this when ready.
        const panel = document.createElement("section");
        panel.className = "askly-panel askly-live-status";
        panel.id = "live-" + requestId;
        panel.setAttribute("role", "status");
        panel.setAttribute("aria-live", "polite");
        panel.style.padding = "18px";
        panel.style.margin = "12px 0";

        const heading = document.createElement("h3");
        heading.className = "askly-panel-title";
        heading.textContent = "Working on your request";
        const status = document.createElement("p");
        status.className = "askly-caption";
        status.textContent = "Preparing your request...";
        status.style.margin = "8px 0 14px";

        const steps = document.createElement("div");
        steps.style.display = "grid";
        steps.style.gap = "8px";
        const indicators = [
            "Prompt optimization",
            "Token compression (SDTC)",
            "Model routing and generation"
        ].map(name => {
            const line = document.createElement("div");
            line.style.display = "flex";
            line.style.alignItems = "center";
            line.style.gap = "10px";
            const mark = document.createElement("span");
            mark.textContent = "○";
            mark.style.fontWeight = "700";
            const label = document.createElement("span");
            label.textContent = name;
            line.append(mark, label);
            steps.appendChild(line);
            return mark;
        });
        const note = document.createElement("p");
        note.className = "askly-caption";
        note.style.marginTop = "12px";
        note.textContent = "Detailed metrics and the formatted response will appear when processing finishes.";
        panel.append(heading, status, steps, note);
        chat.appendChild(panel);

        let running = true;

        function showProgress(data) {
            // Only derive simple stage flags; never expose raw packet content.
            const stage = String(data.stage || "").toLowerCase();
            const optimized = Array.isArray(data.optimized);
            const compressed = Array.isArray(data.metrics);
            const routed = Array.isArray(data.routes);
            indicators[0].textContent = optimized ? "✓" : "○";
            indicators[1].textContent = compressed ? "✓" : "○";
            indicators[2].textContent = routed ? "✓" : "○";

            if (routed) {
                status.textContent = "Generating your response...";
            } else if (compressed || stage.includes("sdtc")) {
                status.textContent = "Preparing the compressed request...";
            } else if (optimized || stage.includes("prompt")) {
                status.textContent = "Optimizing your prompt...";
            } else {
                status.textContent = "Preparing your request...";
            }
        }

        async function poll() {
            while (running) {
                try {
                    const response = await fetch(
                        "/api/runtime/progress/" + encodeURIComponent(requestId),
                        { cache: "no-store" }
                    );
                    if (response.ok && running) {
                        const data = await response.json();
                        if (running && data && data.stage) showProgress(data);
                    }
                } catch (error) {
                    // A polling error must not stop the ongoing model request.
                    console.debug("Progress update unavailable:", error.message);
                }
                if (!running) break;
                await new Promise(resolve => setTimeout(resolve, 500));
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
