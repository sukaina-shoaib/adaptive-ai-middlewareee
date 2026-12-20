

    const asklyFinalMetricsHandle = ChatApp.prototype.handle;

    ChatApp.prototype.handle = function(data) {

        const result = asklyFinalMetricsHandle.call(
            this, data
        );

        if (
            data.status !== "completed" &&
            data.status !== "partial"
        ) {
            return result;
        }

        const display = data.askly_pipeline_display || {};

        const visuals = display.visual_metrics || [];

        const provider =
            display.provider_visual_metrics || {};

        function findCard(name) {

            const labels = Array.from(
                document.querySelectorAll(
                    ".askly-metric-label"
                )
            );

            const label = labels.reverse().find(
                element =>
                    element.textContent.trim() === name
            );

            return label
                ? label.closest(".askly-metric")
                : null;
        }

        function readValues(card) {

            if (!card) return null;

            const match = card.textContent.match(
                /([0-9,]+)\s*→\s*([0-9,]+)/
            );

            if (!match) return null;

            return [
                Number(match[1].replace(/,/g, "")),
                Number(match[2].replace(/,/g, ""))
            ];
        }

        function updateCard(card, name, before, after) {

            if (!card) return;

            if (
                !Number.isFinite(before) ||
                !Number.isFinite(after)
            ) {
                return;
            }

            const reduction = before > 0
                ? ((before-after)/before*100).toFixed(2)
                : "0.00";

            card.replaceChildren();

            const label = document.createElement("div");

            label.className = "askly-metric-label";
            label.textContent = name;

            const values = document.createElement("div");

            values.style.fontSize = "20px";
            values.style.fontWeight = "700";

            values.textContent =
                before.toLocaleString() +
                " → " +
                after.toLocaleString();

            const percent = document.createElement("div");

            
percent.className = "askly-caption";

percent.style.display = "block";
percent.style.padding = "6px 10px";
percent.style.marginTop = "8px";
percent.style.borderRadius = "6px";
percent.style.fontSize = "12px";
percent.style.fontWeight = "600";
percent.style.width = "fit-content";

if (Number(reduction) > 0) {

    percent.style.background = "rgba(34,197,94,0.12)";
    percent.style.color = "#16a34a";

} else if (Number(reduction) < 0) {

    percent.style.background = "rgba(239,68,68,0.12)";
    percent.style.color = "#ef4444";

} else {

    percent.style.background = "rgba(128,128,128,0.12)";
    percent.style.color = "inherit";
}


            percent.textContent =
                "Reduction: " + reduction + "%";

            card.append(label, values, percent);
        }

        function unavailable(card, name) {

            if (!card) return;

            card.replaceChildren();

            const label = document.createElement("div");

            label.className = "askly-metric-label";
            label.textContent = name;

            const value = document.createElement("div");

            value.textContent = "Unavailable";

            const caption = document.createElement("div");

            caption.className = "askly-caption";
            caption.textContent = "Reduction: N/A";

            card.append(label, value, caption);
        }

        const combinedCard = findCard("Combined tokens");
        const promptCard = findCard("Prompt tokens");
        const attachmentCard = findCard("Document tokens");
        const bytesCard = findCard("Combined bytes");

        const combined = readValues(combinedCard);
        const prompt = readValues(promptCard);
        const attachments = readValues(attachmentCard);
        const bytes = readValues(bytesCard);

        // Prevent repeated counting on the same cards.

        if (
            combinedCard &&
            combinedCard.dataset.finalMetrics === "1"
        ) {
            return result;
        }

        if (prompt) {

            updateCard(
                promptCard,
                "Prompt tokens",
                prompt[0],
                prompt[1]
            );
        }

        // Text-only and document-only requests retain
        // their existing compression measurements.

        if (!visuals.length) {

            if (combined) {

                updateCard(
                    combinedCard,
                    "Combined tokens",
                    combined[0],
                    combined[1]
                );
            }

            if (attachments) {

                updateCard(
                    attachmentCard,
                    "Document tokens",
                    attachments[0],
                    attachments[1]
                );
            }

            if (bytes) {

                updateCard(
                    bytesCard,
                    "Combined bytes",
                    bytes[0],
                    bytes[1]
                );
            }

            return result;
        }

        // Overall bytes including binary image data.

        const originalImageBytes = visuals.reduce(
            (sum, item) =>
                sum + Number(item.original_bytes || 0),
            0
        );

        const compressedImageBytes = visuals.reduce(
            (sum, item) =>
                sum + Number(item.compressed_bytes || 0),
            0
        );

        if (bytes) {

            updateCard(
                bytesCard,
                "Combined bytes",
                bytes[0] + originalImageBytes,
                bytes[1] + compressedImageBytes
            );
        }

        
        // Keep actual SDTC text measurements.
        // Document tokens include extracted OCR text.

        if (combined) {

            updateCard(
                combinedCard,
                "Combined tokens",
                combined[0],
                combined[1]
            );
        }

        if (attachments) {

            updateCard(
                attachmentCard,
                "Document tokens",
                attachments[0],
                attachments[1]
            );
        }

        if (combinedCard) {
            combinedCard.dataset.finalMetrics = "1";
        }

        return result;
    };

    

