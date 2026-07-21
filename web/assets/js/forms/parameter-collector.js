(function (window) {
    'use strict';

    const app = window.SnapWrite = window.SnapWrite || {};
    const dom = app.dom;

    if (!dom) {
        throw new Error('SnapWrite.dom must load before parameter-collector.js');
    }

    function collectAll() {
        return {
            paper_width: dom.value('param-paper-width'),
            paper_height: dom.value('param-paper-height'),
            font_size: dom.value('param-font-size'),
            line_spacing: dom.value('param-line-height'),
            word_spacing: dom.value('param-letter-spacing'),
            margin_top: dom.value('param-margin-top'),
            margin_bottom: dom.value('param-margin-bottom'),
            margin_left: dom.value('param-margin-left'),
            margin_right: dom.value('param-margin-right'),
            font_path: dom.value('param-font-file'),
            rate: dom.value('param-scale'),
            ink_color: dom.finalColor('param-ink-color-custom', '#000000'),
            bg_color: dom.finalColor('param-bg-color-custom', '#ffffff'),
            line_spacing_sigma: dom.value('param-line-spacing-random'),
            font_size_sigma: dom.value('param-font-size-random'),
            word_spacing_sigma: dom.value('param-letter-spacing-random'),
            perturb_x_sigma: dom.value('param-horizontal-offset'),
            perturb_y_sigma: dom.value('param-vertical-offset'),
            perturb_theta_sigma: dom.value('param-rotation'),
            ink_bleed_min: dom.value('param-ink-bleed-min'),
            ink_bleed_max: dom.value('param-ink-bleed-max'),
            pressure_min: dom.value('param-pressure-min'),
            pressure_max: dom.value('param-pressure-max'),
            mesh_warp_enabled: dom.checked('param-char-distortion', true),
            mesh_warp_strength: dom.value('param-mesh-warp-strength', '1'),
            glyph_rotation_range: dom.value('param-glyph-rotation', '1.8'),
            glyph_variants: dom.value('param-glyph-variants', '4'),
            formula_supersample_factor: dom.value('param-formula-supersample', '4'),
            global_slant_sigma: dom.value('param-italic-random'),
            baseline_wave_amp_sigma: dom.value('param-baseline-amplitude'),
            ocr_recover_formulas: dom.checked('param-formula-recovery', true),
            ocr_mark_code_context: dom.checked('param-code-context', true),
            ocr_enhance_mode: dom.value('param-ocr-enhance-mode', 'unsharp'),
            ocr_text_min_score: dom.value('param-ocr-text-min-score', '0'),
            ocr_formula_threshold: dom.value('param-ocr-formula-threshold', '5'),
            formula_rec_use_ocr_candidates: dom.checked('param-formula-use-ocr-candidates', true),
            formula_rec_retry_on_invalid: dom.checked('param-formula-retry-invalid', false),
            formula_rec_crop_pad: dom.value('param-formula-crop-pad', '1'),
            pipeline_use_doc_orientation: true,
            pipeline_use_doc_unwarping: dom.checked('input-ocr-correct', true),
            ocr_device: dom.checked('model-gpu', true) ? 'gpu' : 'cpu',
            layout_model_dir: dom.value('model-layout', 'PP-DocLayout-L_infer'),
            formula_model_dir: dom.value('model-formula', 'PP-FormulaNet_plus-M_infer'),
            merge_breaks: dom.checked('model-merge-lines', true),
            cleanup_source_images: dom.checked('param-cleanup-source-images', false),
        };
    }

    app.params = Object.freeze({collectAll});
})(window);
