(function (window) {
    'use strict';

    const app = window.SnapWrite = window.SnapWrite || {};
    const dom = app.dom;
    const backend = app.backend;
    const params = app.params;

    function setBusy(button, busy) {
        if (!button) return;
        if (busy) {
            button.dataset.originalHtml = button.innerHTML;
            button.innerHTML = '<span class="vertical-text text-xs font-extrabold text-gray-500">生成中</span>';
            button.disabled = true;
            button.classList.add('opacity-70', 'cursor-not-allowed');
            return;
        }
        if (button.dataset.originalHtml !== undefined) {
            button.innerHTML = button.dataset.originalHtml;
            delete button.dataset.originalHtml;
        }
        button.disabled = false;
        button.classList.remove('opacity-70', 'cursor-not-allowed');
    }

    async function generateSingle() {
        const button = dom.byId('btn-generate-single');
        const text = dom.value('input-text-content').trim();
        if (!text) {
            window.alert('请输入需要生成的文本！');
            return;
        }

        setBusy(button, true);
        try {
            const response = await backend.call('generate_single_text', params.collectAll(), text);
            if (response && response.status === 'success') {
                if (typeof window.refreshPreviewManager === 'function') {
                    window.refreshPreviewManager('temp_preview');
                }
                return;
            }
            window.alert(`生成失败: ${(response && response.message) || '未知错误'}`);
        } catch (error) {
            console.error('Generate request failed:', error);
            window.alert(`生成请求失败: ${error.message || error}`);
        } finally {
            setBusy(button, false);
        }
    }

    function bind() {
        dom.byId('btn-generate-single')?.addEventListener('click', generateSingle);
    }

    app.generation = Object.freeze({bind, generateSingle});
})(window);
