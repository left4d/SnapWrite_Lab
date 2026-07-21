/**
 * 配置保存与加载模块
 * 负责收集 UI 状态打包给 Python 保存，以及接收 Python 读取的 JSON 并还原 UI。
 */
(function registerConfigManager(global) {
    'use strict';

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    function initConfigManager() {
    const btnSave = document.querySelector('.config-toolbar button:nth-child(3)');
    const btnLoad = document.querySelector('.config-toolbar button:nth-child(2)');
    const inputConfigName = document.getElementById('config-name-input');

    if (!btnSave || !btnLoad) return;

    // --- 辅助函数：安全地设置输入框的值 ---
    function setInputValue(id, value) {
        const el = document.getElementById(id);
        if (el && value !== undefined && value !== null) {
            if (el.type === 'checkbox') {
                el.checked = value;
            } else {
                el.value = value;
            }
            // 触发 input/change 事件，让那些依赖事件的滑块（如 range-output.js）自动更新
            el.dispatchEvent(new Event('input'));
            el.dispatchEvent(new Event('change'));
        }
    }

    // ==========================================
    // 1. 保存配置
    // ==========================================
    btnSave.addEventListener('click', async () => {
        if (typeof collectAllParams !== 'function') {
            alert("配置收集引擎未就绪！");
            return;
        }

        const currentConfig = collectAllParams();
        
        // 🌟 核心修复：精准读取 theme-manager 打包的 JSON 状态
        let themeState = { preset: 'sage', mode: 'system', custom: null };
        try {
            const savedTheme = JSON.parse(localStorage.getItem('handwrite.theme.v2'));
            if (savedTheme) themeState = savedTheme;
        } catch(e) {}

        currentConfig.ui_theme_mode = themeState.mode;
        currentConfig.ui_theme_preset = themeState.preset;
        currentConfig.ui_theme_custom = themeState.custom;

        try {
            if (window.pywebview && window.pywebview.api) {
                const originalText = btnSave.innerText;
                btnSave.innerText = "保存中...";
                btnSave.disabled = true;

                const response = await window.pywebview.api.save_config(currentConfig);

                if (response.status === 'success') {
                    const fileName = response.path.split(/[/\\]/).pop();
                    if (inputConfigName) inputConfigName.value = fileName;
                } else if (response.status === 'error') {
                    alert("保存配置失败: " + response.message);
                }

                btnSave.innerText = originalText;
                btnSave.disabled = false;
            }
        } catch (error) {
            console.error("保存配置报错:", error);
            btnSave.disabled = false;
        }
    });

    // ==========================================
    // 2. 加载配置
    // ==========================================
    btnLoad.addEventListener('click', async () => {
        try {
            if (window.pywebview && window.pywebview.api) {
                const originalText = btnLoad.innerText;
                btnLoad.innerText = "读取中...";
                btnLoad.disabled = true;

                const response = await window.pywebview.api.load_config();

                if (response.status === 'success' && response.data) {
                    const data = response.data;

                    // --- 还原基础排版 ---
                    setInputValue('param-paper-width', data.paper_width);
                    setInputValue('param-paper-height', data.paper_height);
                    setInputValue('param-font-size', data.font_size);
                    setInputValue('param-line-height', data.line_spacing);
                    setInputValue('param-letter-spacing', data.word_spacing);
                    setInputValue('param-margin-top', data.margin_top);
                    setInputValue('param-margin-bottom', data.margin_bottom);
                    setInputValue('param-margin-left', data.margin_left);
                    setInputValue('param-margin-right', data.margin_right);

                    // --- 还原字体与倍率 ---
                    setInputValue('param-font-file', data.font_path);
                    setInputValue('param-scale', data.rate);

                    // --- 还原墨水和纸张颜色 ---
                    const inkCustom = document.getElementById('param-ink-color-custom');
                    if (inkCustom && data.ink_color) {
                        inkCustom.value = data.ink_color;
                        inkCustom.dataset.finalColor = data.ink_color;
                    }
                    const bgCustom = document.getElementById('param-bg-color-custom');
                    if (bgCustom && data.bg_color) {
                        bgCustom.value = data.bg_color;
                        bgCustom.dataset.finalColor = data.bg_color;
                    }

                    // --- 还原随机扰动 ---
                    setInputValue('param-line-spacing-random', data.line_spacing_sigma);
                    setInputValue('param-font-size-random', data.font_size_sigma);
                    setInputValue('param-letter-spacing-random', data.word_spacing_sigma);
                    setInputValue('param-horizontal-offset', data.perturb_x_sigma);
                    setInputValue('param-vertical-offset', data.perturb_y_sigma);
                    setInputValue('param-rotation', data.perturb_theta_sigma);

                    // --- 还原高级配置 ---
                    setInputValue('param-ink-bleed-min', data.ink_bleed_min);
                    setInputValue('param-ink-bleed-max', data.ink_bleed_max);
                    setInputValue('param-pressure-min', data.pressure_min);
                    setInputValue('param-pressure-max', data.pressure_max);
                    setInputValue('param-char-distortion', data.mesh_warp_enabled);
                    setInputValue('param-mesh-warp-strength', data.mesh_warp_strength);
                    setInputValue('param-glyph-rotation', data.glyph_rotation_range);
                    setInputValue('param-glyph-variants', data.glyph_variants);
                    setInputValue('param-formula-supersample', data.formula_supersample_factor);
                    setInputValue('param-italic-random', data.global_slant_sigma);
                    setInputValue('param-baseline-amplitude', data.baseline_wave_amp_sigma);

                    // --- 还原 OCR 选项与模型选择 ---
                    setInputValue('param-formula-recovery', data.ocr_recover_formulas);
                    setInputValue('param-code-context', data.ocr_mark_code_context);
                    setInputValue('param-ocr-enhance-mode', data.ocr_enhance_mode);
                    setInputValue('param-ocr-text-min-score', data.ocr_text_min_score);
                    setInputValue('param-ocr-formula-threshold', data.ocr_formula_threshold);
                    setInputValue('param-formula-use-ocr-candidates', data.formula_rec_use_ocr_candidates);
                    setInputValue('param-formula-retry-invalid', data.formula_rec_retry_on_invalid);
                    setInputValue('param-formula-crop-pad', data.formula_rec_crop_pad);
                    setInputValue('param-cleanup-source-images', data.cleanup_source_images);
                    setInputValue('input-ocr-correct', data.pipeline_use_doc_unwarping);
                    setInputValue('model-gpu', data.ocr_device === "gpu");
                    setInputValue('model-layout', data.layout_model_dir);
                    setInputValue('model-formula', data.formula_model_dir);
                    setInputValue('model-merge-lines', data.merge_breaks);

                    // 🌟 核心修复：还原主题与自定义色彩状态
                    if (data.ui_theme_mode || data.ui_theme_preset) {
                        // 1. 如果保存的是自定义主题，强行写入自定义颜色板并触发更新
                        if (data.ui_theme_preset === "custom" && data.ui_theme_custom) {
                            // 计算当前的明暗方案
                            const scheme = data.ui_theme_mode === "system" ? 
                                (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") 
                                : data.ui_theme_mode;
                            
                            if (data.ui_theme_custom[scheme]) {
                                const customColors = data.ui_theme_custom[scheme];
                                const bgPicker = document.getElementById("picker-bg");
                                const surfacePicker = document.getElementById("picker-surface");
                                const accentPicker = document.getElementById("picker-accent");
                                
                                if (bgPicker && customColors.bg) bgPicker.value = customColors.bg;
                                if (surfacePicker && customColors.surface) surfacePicker.value = customColors.surface;
                                if (accentPicker && customColors.accent) accentPicker.value = customColors.accent;
                                
                                // 触发一次 input 事件，通知 theme-manager 重新计算整个 UI 的色板
                                if (bgPicker) bgPicker.dispatchEvent(new Event('input'));
                            }
                        } else {
                            // 如果是系统预设主题，直接模拟点击对应的按钮
                            const presetBtn = document.querySelector(`[data-theme-preset="${data.ui_theme_preset}"]`);
                            if (presetBtn) presetBtn.click();
                        }
                        
                        // 2. 最后还原明暗模式（深色/浅色/跟随系统）
                        const modeBtn = document.querySelector(`[data-theme-mode="${data.ui_theme_mode}"]`);
                        if (modeBtn) modeBtn.click();
                    }

                    const fileName = response.path.split(/[/\\]/).pop();
                    if (inputConfigName) inputConfigName.value = fileName;

                } else if (response.status === 'error') {
                    alert("加载配置失败: " + response.message);
                }

                btnLoad.innerText = originalText;
                btnLoad.disabled = false;
            }
        } catch (error) {
            console.error("加载配置报错:", error);
            btnLoad.disabled = false;
        }
    });
    }

    app.modules.initConfigManager = initConfigManager;
})(window);