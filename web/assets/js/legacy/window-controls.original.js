(function registerWindowControls(global) {
    "use strict";

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    async function callWindowApi(action) {
        const api = global.pywebview && global.pywebview.api;
        if (!api) return;

        try {
            if (action === 'minimize') await api.minimize_window();
            else if (action === 'maximize') await api.maximize_window();
            else if (action === 'restore') await api.restore_window(); // 新增的还原调用
            else if (action === 'close') await api.close_window();
        } catch (error) {
            console.error(`执行窗口操作 ${action} 时发生错误:`, error);
        }
    }

    function initWindowControls() {
        const maxRestoreBtn = document.getElementById('btn-maximize-restore');

        // 1. 核心修复：监听真实窗口变化，避免状态不同步
        window.addEventListener('resize', () => {
            if (!maxRestoreBtn) return;
            // 判断逻辑：如果当前窗口宽度 >= 屏幕可用宽度的 98%，则认为是最大化
            const isMax = window.outerWidth >= screen.availWidth * 0.98;
            
            if (isMax) {
                maxRestoreBtn.classList.add('is-maximized');
            } else {
                maxRestoreBtn.classList.remove('is-maximized');
            }
        });

        // 2. 按钮点击事件
        document.querySelectorAll("[data-window-action]").forEach((button) => {
            const action = button.dataset.windowAction;

            button.addEventListener("click", () => {
                if (action === 'maximize') {
                    // 如果当前 UI 已经是最大化状态，则调用 restore；否则调用 maximize
                    if (button.classList.contains('is-maximized')) {
                        callWindowApi('restore');
                    } else {
                        callWindowApi('maximize');
                    }
                } else {
                    callWindowApi(action);
                }
            });
        });
    }

    app.modules.initWindowControls = initWindowControls;
    document.addEventListener('DOMContentLoaded', initWindowControls);
})(window);