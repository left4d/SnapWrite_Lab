(function (window) {
    'use strict';

    const app = window.SnapWrite = window.SnapWrite || {};

    function getApi() {
        return window.pywebview && window.pywebview.api
            ? window.pywebview.api
            : null;
    }

    function requireApi() {
        const api = getApi();
        if (!api) {
            throw new Error('后端尚未连接，请通过桌面程序打开此页面。');
        }
        return api;
    }

    async function call(method, ...args) {
        const api = requireApi();
        if (typeof api[method] !== 'function') {
            throw new Error(`后端接口不存在: ${method}`);
        }
        return api[method](...args);
    }

    app.backend = Object.freeze({getApi, requireApi, call});
})(window);
