(function bootstrapHandwriteApp(global) {
    'use strict';

    const app = global.HandwriteApp = global.HandwriteApp || {};
    const modules = app.modules || {};

    function start() {
        [
            modules.initThemeManager,
            modules.initWindowControls,
            modules.initPageNavigation,
            modules.initParameterTabs,
            modules.initAdvancedTabs,
            modules.initRangeOutputs,
            modules.initMechanismModal,
            modules.initTerminalLink,
            modules.initVisualParams,
            modules.initCustomControls,
            modules.initPreviewManager,
            modules.initGenerateActions,
            modules.initConfigManager
        ].forEach((initialize) => {
            if (typeof initialize === 'function') initialize();
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', start, { once: true });
    } else {
        start();
    }
})(window);
