(function registerRangeOutputs(global) {
    "use strict";

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    function formatValue(range) {
        const raw = Number(range.value);
        const decimals = Number(range.dataset.outputDecimals);
        const prefix = range.dataset.outputPrefix || "";
        const suffix = range.dataset.outputSuffix || "";
        const value = Number.isFinite(decimals) && Number.isFinite(raw)
            ? raw.toFixed(Math.max(0, decimals))
            : range.value;
        return `${prefix}${value}${suffix}`;
    }

    function initRangeOutputs() {
        document.querySelectorAll('input[type="range"][data-output]').forEach((range) => {
            const output = document.getElementById(range.dataset.output);

            function syncValue() {
                if (output) output.textContent = formatValue(range);
            }

            range.addEventListener("input", syncValue);
            range.addEventListener("change", syncValue);
            syncValue();
        });
    }

    app.modules.initRangeOutputs = initRangeOutputs;
})(window);
