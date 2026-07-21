(function registerGenerateActions(global) {
    'use strict';

    const app = global.SnapWrite || global.HandwriteApp;
    if (!app || !app.params || !app.generation || !app.ocrActions) {
        throw new Error('Generate action dependencies were not loaded in the expected order.');
    }
    app.modules = app.modules || {};

    // Preserve the historical global extension point as soon as dependencies
    // are loaded; event binding still happens once through main.js.
    global.collectAllParams = app.params.collectAll;

    function initGenerateActions() {
        app.generation.bind();
        app.ocrActions.bind();
    }

    app.modules.initGenerateActions = initGenerateActions;
})(window);
