(function (window) {
    'use strict';

    const app = window.SnapWrite = window.SnapWrite || {};
    const dom = app.dom;
    const backend = app.backend;
    const params = app.params;

    async function browseFolder() {
        try {
            const response = await backend.call('select_ocr_folder');
            if (response && response.status === 'success') {
                const input = dom.byId('input-ocr-folder');
                if (input) input.value = response.path;
            }
        } catch (error) {
            console.error('Folder selection failed:', error);
            window.alert(error.message || String(error));
        }
    }

    async function executeBatch(aiSettings = null) {
        const folder = dom.value('input-ocr-folder').trim();
        if (!folder) {
            window.alert('请先选择或输入包含图片的文件夹！');
            return;
        }

        const payload = params.collectAll();
        payload.image_folder = folder;
        if (aiSettings) payload.ai_ocr = aiSettings;
        payload.enhance = dom.checked('input-ocr-enhance', false);
        payload.ocr_model_type = dom.value('model-ocr', 'PP-OCRv5_mobile');

        try {
            const response = await backend.call('execute_batch_ocr', payload);
            if (response && (response.status === 'busy' || response.status === 'error')) {
                window.alert(response.message || '无法启动批量任务');
            } else if (response?.status === 'started') {
                dom.byId('ai-dialog')?.close();
                document.querySelector('[data-page-target="terminal"]')?.click();
            }
        } catch (error) {
            console.error('Batch OCR request failed:', error);
            window.alert(`批量 OCR 启动失败: ${error.message || error}`);
        }
    }

    function bind() {
        dom.byId('btn-browse-ocr-folder')?.addEventListener('click', browseFolder);
        dom.byId('btn-execute-ocr')?.addEventListener('click', () => executeBatch());
        const dialog = dom.byId('ai-dialog');
        function editSettings(field = 'ai-url') {
            dialog.close();
            document.querySelector('[data-page-target="advanced"]')?.click();
            dom.byId('advanced-tab-handwriting').click();
            dom.byId('ai-settings').scrollIntoView({block: 'nearest'});
            dom.byId(field).focus();
        }
        dom.byId('ai-edit')?.addEventListener('click', () => editSettings());
        dom.byId('btn-ai-ocr')?.addEventListener('click', () => {
            if (!dom.value('input-ocr-folder').trim()) {
                window.alert('请先选择或输入包含图片的文件夹！');
                return;
            }
            const address = dom.value('ai-url').trim();
            let url;
            try {
                url = new URL(address);
            } catch {
                return editSettings();
            }
            const model = dom.value('ai-model').trim();
            if (!model) return editSettings('ai-model');
            if (!['localhost', '127.0.0.1', '[::1]'].includes(url.hostname) && !dom.value('ai-key').trim()) {
                return editSettings('ai-key');
            }
            dom.byId('ai-summary').textContent = [dom.value('input-ocr-folder'), url.origin + url.pathname, model].join('\n');
            dialog.showModal();
        });
        dom.byId('ai-cancel')?.addEventListener('click', () => dialog.close());
        dom.byId('ai-confirm')?.addEventListener('submit', event => {
            event.preventDefault();
            executeBatch({
                protocol: dom.checked('ai-anthropic') ? 'anthropic' : 'openai',
                url: dom.value('ai-url').trim(),
                model: dom.value('ai-model').trim(),
                api_key: dom.value('ai-key').trim(),
            });
        });
    }

    app.ocrActions = Object.freeze({bind, browseFolder, executeBatch});
})(window);
