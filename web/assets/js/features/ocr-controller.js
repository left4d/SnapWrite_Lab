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

    async function executeBatch() {
        const folder = dom.value('input-ocr-folder').trim();
        if (!folder) {
            window.alert('请先选择或输入包含图片的文件夹！');
            return;
        }

        const payload = params.collectAll();
        payload.image_folder = folder;
        payload.enhance = dom.checked('input-ocr-enhance', false);
        payload.ocr_model_type = dom.value('model-ocr', 'PP-OCRv5_mobile');

        try {
            const response = await backend.call('execute_batch_ocr', payload);
            if (response && (response.status === 'busy' || response.status === 'error')) {
                window.alert(response.message || '无法启动批量任务');
            }
        } catch (error) {
            console.error('Batch OCR request failed:', error);
            window.alert(`批量 OCR 启动失败: ${error.message || error}`);
        }
    }

    function bind() {
        dom.byId('btn-browse-ocr-folder')?.addEventListener('click', browseFolder);
        dom.byId('btn-execute-ocr')?.addEventListener('click', executeBatch);
    }

    app.ocrActions = Object.freeze({bind, browseFolder, executeBatch});
})(window);
