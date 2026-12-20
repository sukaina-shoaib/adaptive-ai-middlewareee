

(function () {
    const style = document.createElement("style");

    style.textContent = `
        #chat .askly-compare {
            display: grid !important;
            grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
            gap: 16px !important;
            width: 100% !important;
            min-width: 0 !important;
            align-items: start !important;
        }

        #chat .askly-compare > * {
            min-width: 0 !important;
            max-width: 100% !important;
            overflow-wrap: anywhere !important;
        }

        #chat .askly-compare img {
            width: 100%;
            max-width: 100%;
            height: auto;
            object-fit: contain;
        }

        #chat .askly-compare pre {
            max-width: 100%;
            overflow-x: auto;
        }
    `;

    document.head.appendChild(style);
})();
