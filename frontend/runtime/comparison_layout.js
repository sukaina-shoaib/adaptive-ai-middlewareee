

(function () {
    const style = document.createElement("style");

    // CSS is loaded by frontend_assets.py in the original cascade order.
    style.textContent = __ASKLY_CSS__;

    document.head.appendChild(style);
})();
