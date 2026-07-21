(function registerWindowControls(global) {
    'use strict';

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    async function callWindowApi(action) {
        const api = global.pywebview && global.pywebview.api;
        if (!api) return;

        try {
            const methodByAction = {
                minimize: 'minimize_window',
                maximize: 'maximize_window',
                restore: 'restore_window',
                close: 'close_window'
            };
            const method = methodByAction[action];
            if (method && typeof api[method] === 'function') {
                await api[method]();
            }
        } catch (error) {
            console.error(`执行窗口操作 ${action} 时发生错误:`, error);
        }
    }

    function initWindowControls() {
        const maxRestoreButton = document.getElementById('btn-maximize-restore');

        function syncMaximizedState() {
            if (!maxRestoreButton || !global.screen) return;
            const availableWidth = Number(global.screen.availWidth || 0);
            const isMaximized = availableWidth > 0 && global.outerWidth >= availableWidth * 0.98;
            maxRestoreButton.classList.toggle('is-maximized', isMaximized);
        }

        global.addEventListener('resize', syncMaximizedState);
        syncMaximizedState();

        document.querySelectorAll('[data-window-action]').forEach((button) => {
            button.addEventListener('click', () => {
                const configuredAction = button.dataset.windowAction;
                const action = configuredAction === 'maximize' && button.classList.contains('is-maximized')
                    ? 'restore'
                    : configuredAction;
                callWindowApi(action);
            });
        });
    }

    app.modules.initWindowControls = initWindowControls;
})(window);
