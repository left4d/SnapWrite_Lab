(function (window, document) {
    'use strict';

    const app = window.SnapWrite = window.SnapWrite || {};

    function byId(id) {
        return document.getElementById(id);
    }

    function value(id, fallback = '') {
        const element = byId(id);
        return element && element.value !== undefined ? element.value : fallback;
    }

    function checked(id, fallback = false) {
        const element = byId(id);
        return element && element.checked !== undefined ? Boolean(element.checked) : fallback;
    }

    function finalColor(id, fallback) {
        const element = byId(id);
        return element && element.dataset && element.dataset.finalColor
            ? element.dataset.finalColor
            : fallback;
    }

    app.dom = Object.freeze({byId, value, checked, finalColor});
})(window, document);
