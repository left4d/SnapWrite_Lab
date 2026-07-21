(function registerSplash(global) {
    'use strict';

    const card = document.querySelector('.startup-card');
    const status = document.getElementById('startup-status');
    const detail = document.getElementById('startup-detail');
    const bar = document.getElementById('startup-progress-bar');
    const percent = document.getElementById('startup-percent');
    const closeButton = document.getElementById('startup-close');

    if (closeButton) {
        closeButton.addEventListener('click', async () => {
            closeButton.disabled = true;
            try {
                if (global.pywebview && global.pywebview.api && global.pywebview.api.close_startup) {
                    await global.pywebview.api.close_startup();
                }
            } catch (error) {
                closeButton.disabled = false;
            }
        });
    }

    function setProgress(value) {
        if (value === null || value === undefined || Number.isNaN(Number(value))) return;
        const normalized = Math.max(0, Math.min(100, Math.round(Number(value))));
        bar.style.width = `${normalized}%`;
        percent.textContent = `${normalized}%`;
    }

    global.SnapWriteSplash = Object.freeze({
        update(message, description, progress) {
            card.classList.remove('is-error');
            if (message) status.textContent = message;
            if (description) detail.textContent = description;
            setProgress(progress);
        },
        fail(message, description) {
            card.classList.add('is-error');
            status.textContent = message || '启动失败';
            detail.textContent = description || '请检查本地资源后重新启动';
            setProgress(100);
        },
    });
})(window);
