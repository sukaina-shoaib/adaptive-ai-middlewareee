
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
