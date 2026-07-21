(function establishApplicationNamespace(global) {
    'use strict';

    // The legacy frontend used HandwriteApp while the refactored generation
    // modules initially used SnapWrite. Keep one shared object so modules can
    // migrate independently without duplicate global state.
    const app = global.HandwriteApp || global.SnapWrite || {};
    app.modules = app.modules || {};
    app.data = app.data || {};

    global.HandwriteApp = app;
    global.SnapWrite = app;
})(window);
