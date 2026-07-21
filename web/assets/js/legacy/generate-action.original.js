/**
 * 统一收集所有的界面参数 (复用逻辑)
 */
function collectAllParams() {
    return {
        // --- 基础排版 ---
        paper_width: document.getElementById('param-paper-width').value,
        paper_height: document.getElementById('param-paper-height').value,
        font_size: document.getElementById('param-font-size').value,
        line_spacing: document.getElementById('param-line-height').value,
        word_spacing: document.getElementById('param-letter-spacing').value,
        margin_top: document.getElementById('param-margin-top').value,
        margin_bottom: document.getElementById('param-margin-bottom').value,
        margin_left: document.getElementById('param-margin-left').value,
        margin_right: document.getElementById('param-margin-right').value,

        // --- 字体、颜色与倍率 ---
        font_path: document.getElementById('param-font-file').value,
        rate: document.getElementById('param-scale').value,
        ink_color: document.getElementById('param-ink-color-custom').dataset.finalColor,
        bg_color: document.getElementById('param-bg-color-custom').dataset.finalColor,

        // --- 随机扰动 ---
        line_spacing_sigma: document.getElementById('param-line-spacing-random').value,
        font_size_sigma: document.getElementById('param-font-size-random').value,
        word_spacing_sigma: document.getElementById('param-letter-spacing-random').value,
        perturb_x_sigma: document.getElementById('param-horizontal-offset').value,
        perturb_y_sigma: document.getElementById('param-vertical-offset').value,
        perturb_theta_sigma: document.getElementById('param-rotation').value,

        // --- 高级配置 ---
        ink_bleed_min: document.getElementById('param-ink-bleed-min').value,
        ink_bleed_max: document.getElementById('param-ink-bleed-max').value,
        pressure_min: document.getElementById('param-pressure-min').value,
        pressure_max: document.getElementById('param-pressure-max').value,
        mesh_warp_enabled: document.getElementById('param-char-distortion').checked,
        global_slant_sigma: document.getElementById('param-italic-random').value,
        baseline_wave_amp_sigma: document.getElementById('param-baseline-amplitude').value,
        
        // --- OCR 选项与模型选择 ---
        ocr_recover_formulas: document.getElementById('param-formula-recovery').checked,
        ocr_mark_code_context: document.getElementById('param-code-context').checked,
        pipeline_use_doc_unwarping: document.getElementById('input-ocr-correct') ? document.getElementById('input-ocr-correct').checked : true,
        ocr_device: document.getElementById('model-gpu') && document.getElementById('model-gpu').checked ? "gpu" : "cpu",
        layout_model_dir: document.getElementById('model-layout') ? document.getElementById('model-layout').value : "PP-DocLayout-L_infer",
        formula_model_dir: document.getElementById('model-formula') ? document.getElementById('model-formula').value : "PP-FormulaNet_plus-M_infer",
        merge_breaks: document.getElementById('model-merge-lines') ? document.getElementById('model-merge-lines').checked : true
    };
}

document.addEventListener('DOMContentLoaded', () => {
    // ==========================================
    // 1. 单次文本生成逻辑
    // ==========================================
    const btnGenerate = document.getElementById('btn-generate-single');
    const textInput = document.getElementById('input-text-content');

    if (btnGenerate) {
        btnGenerate.addEventListener('click', async () => {
            const text = textInput.value;
            if (!text.trim()) { alert("请输入需要生成的文本！"); return; }

            const params = collectAllParams();
            const originalHtml = btnGenerate.innerHTML;
            btnGenerate.innerHTML = `<span class="vertical-text text-xs font-extrabold text-gray-500">生成中</span>`;
            btnGenerate.disabled = true;
            btnGenerate.classList.add('opacity-70', 'cursor-not-allowed');

            try {
                if (window.pywebview && window.pywebview.api) {
                    const response = await window.pywebview.api.generate_single_text(params, text);
                    if (response.status === 'success' && response.images.length > 0) {
                        if (window.refreshPreviewManager) window.refreshPreviewManager('temp_preview');
                    } else {
                        alert("生成失败: " + response.message);
                    }
                }
            } catch (error) {
                console.error("API 调用报错:", error);
            } finally {
                btnGenerate.innerHTML = originalHtml;
                btnGenerate.disabled = false;
                btnGenerate.classList.remove('opacity-70', 'cursor-not-allowed');
            }
        });
    }

    // ==========================================
    // 2. 批量 OCR 文件夹选择
    // ==========================================
    const btnBrowse = document.getElementById('btn-browse-ocr-folder');
    const inputFolder = document.getElementById('input-ocr-folder');
    if (btnBrowse && inputFolder) {
        btnBrowse.addEventListener('click', async () => {
            if (window.pywebview && window.pywebview.api) {
                const res = await window.pywebview.api.select_ocr_folder();
                if (res.status === 'success') inputFolder.value = res.path;
            }
        });
    }

    // ==========================================
    // 3. 触发后台批量 OCR 流水线
    // ==========================================
    const btnExecuteOcr = document.getElementById('btn-execute-ocr');
    if (btnExecuteOcr && inputFolder) {
        btnExecuteOcr.addEventListener('click', async () => {
            const folderPath = inputFolder.value.trim();
            if (!folderPath) {
                alert("请先选择或输入包含图片的文件夹！");
                return;
            }

            const params = collectAllParams();
            // 补充特殊的批量参数
            params.image_folder = folderPath;
            params.enhance = document.getElementById('input-ocr-enhance') ? document.getElementById('input-ocr-enhance').checked : false;
            
            // 拿到 OCR 模型的中文名称，然后映射给后端
            const ocrModelSelect = document.getElementById('model-ocr');
            params.ocr_model_type = ocrModelSelect ? ocrModelSelect.value : "PP-OCRv5_mobile";

            if (window.pywebview && window.pywebview.api) {
                // 通知 Python 开始后台线程
                await window.pywebview.api.execute_batch_ocr(params);
            }
        });
    }
});