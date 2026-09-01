'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');

const elements = new Map();
function field(id, value = '', checked = undefined, finalColor = undefined) {
    const element = {
        id,
        value,
        dataset: {},
        classList: {add() {}, remove() {}},
        addEventListener() {},
        innerHTML: '',
        disabled: false,
    };
    if (checked !== undefined) element.checked = checked;
    if (finalColor !== undefined) element.dataset.finalColor = finalColor;
    elements.set(id, element);
    return element;
}

global.window = {
    alert() {},
    pywebview: {
        api: {
            echo(value) { return Promise.resolve(value); },
        },
    },
};
global.document = {
    getElementById(id) { return elements.get(id) || null; },
    addEventListener() {},
};

field('param-paper-width', '1600');
field('param-paper-height', '2400');
field('param-font-size', '14');
field('param-line-height', '20');
field('param-letter-spacing', '1.2');
field('param-margin-top', '4');
field('param-margin-bottom', '4');
field('param-margin-left', '4');
field('param-margin-right', '4');
field('param-font-file', '/fonts/demo.ttf');
field('param-scale', '4');
field('param-ink-color-custom', '', undefined, '#112233');
field('param-bg-color-custom', '', undefined, '#ffffff');
field('param-char-distortion', '', true);
field('param-mesh-warp-strength', '1.25');
field('param-glyph-rotation', '2.2');
field('param-glyph-variants', '6');
field('param-formula-supersample', '4');
field('param-italic-random', '0.06');
field('param-baseline-amplitude', '0.55');
field('param-formula-recovery', '', true);
field('param-code-context', '', false);
field('param-ocr-enhance-mode', 'contrast');
field('param-ocr-text-min-score', '0.35');
field('param-ocr-formula-threshold', '12');
field('param-formula-use-ocr-candidates', '', true);
field('param-formula-retry-invalid', '', true);
field('param-formula-crop-pad', '1.25');
field('input-ocr-correct', '', true);
field('model-gpu', '', false);
field('model-layout', 'layout-model');
field('model-formula', 'formula-model');
field('model-merge-lines', '', true);
field('param-cleanup-source-images', '', false);

const web = path.resolve(__dirname, '..', 'web', 'assets', 'js');
[
    'core/snapwrite.js',
    'core/dom.js',
    'services/backend-client.js',
    'forms/parameter-collector.js',
    'features/generation-controller.js',
    'features/ocr-controller.js',
    'modules/generate-action.js',
].forEach((relative) => require(path.join(web, relative)));

const params = window.SnapWrite.params.collectAll();
assert.strictEqual(params.paper_width, '1600');
assert.strictEqual(params.ink_color, '#112233');
assert.strictEqual(params.ocr_mark_code_context, false);
assert.strictEqual(params.ocr_device, 'cpu');
assert.strictEqual(params.layout_model_dir, 'layout-model');
assert.strictEqual(params.global_slant_sigma, '0.06');
assert.strictEqual(params.baseline_wave_amp_sigma, '0.55');
assert.strictEqual(params.mesh_warp_strength, '1.25');
assert.strictEqual(params.glyph_rotation_range, '2.2');
assert.strictEqual(params.glyph_variants, '6');
assert.strictEqual(params.ocr_enhance_mode, 'contrast');
assert.strictEqual(params.ocr_text_min_score, '0.35');
assert.strictEqual(params.ocr_formula_threshold, '12');
assert.strictEqual(params.formula_rec_retry_on_invalid, true);
assert.strictEqual(params.formula_rec_crop_pad, '1.25');
assert.strictEqual(params.cleanup_source_images, false);
assert.strictEqual(window.collectAllParams, window.SnapWrite.params.collectAll);

const html = fs.readFileSync(path.resolve(__dirname, '..', 'web', 'index.html'), 'utf8');
const themeManager = fs.readFileSync(path.join(web, 'modules', 'theme-manager.js'), 'utf8');
const themeCss = fs.readFileSync(path.resolve(__dirname, '..', 'web', 'assets', 'css', 'theme-components.css'), 'utf8');
assert.strictEqual((html.match(/data-theme-preset=/g) || []).length, 8);
assert.ok(html.includes('param-cleanup-source-images'));
assert.ok(themeManager.includes('teal:') && themeManager.includes('orange:'));
assert.ok(themeCss.includes('select.select option'));
assert.ok(themeCss.includes('border-radius: var(--radius-sm) !important') || themeCss.includes('border-radius: 10px !important'));
assert.ok(html.includes('id="btn-open-preview"'));
assert.ok(html.includes('id="preview-container"'));
const previewManager = fs.readFileSync(path.join(web, 'modules', 'preview-manager.js'), 'utf8');
assert.ok(previewManager.includes('open_output_image'));
assert.ok(previewManager.includes("btnOpenPreview.addEventListener('click'"));

const customControls = fs.readFileSync(path.join(web, 'modules', 'custom-controls.js'), 'utf8');
const customControlsCss = fs.readFileSync(path.resolve(__dirname, '..', 'web', 'assets', 'css', 'custom-controls.css'), 'utf8');
assert.ok(html.includes('assets/js/modules/custom-controls.js'));
assert.ok(customControls.includes('initCustomControls'));
assert.ok(customControls.includes("document.querySelectorAll('select')"));
assert.ok(customControls.includes('document.querySelectorAll(\'input[type="color"]\')'));
assert.ok(customControlsCss.includes('.custom-select-menu'));
assert.ok(customControlsCss.includes('.custom-color-panel'));

assert.ok(html.includes('data-advanced-target="mechanisms"'));
assert.ok(html.includes('param-ocr-text-min-score'));
assert.ok(html.includes('param-formula-crop-pad'));
assert.ok(html.includes('param-mesh-warp-strength'));
const splashHtml = fs.readFileSync(path.resolve(__dirname, '..', 'web', 'splash.html'), 'utf8');
const splashCss = fs.readFileSync(path.resolve(__dirname, '..', 'web', 'assets', 'css', 'splash.css'), 'utf8');
const splashJs = fs.readFileSync(path.resolve(__dirname, '..', 'web', 'assets', 'js', 'modules', 'splash.js'), 'utf8');
assert.ok(splashHtml.includes('assets/js/modules/splash.js'));
assert.ok(splashHtml.includes('startup-progress-bar'));
assert.ok(splashJs.includes('SnapWriteSplash'));
assert.ok(splashCss.includes('.startup-card'));

window.SnapWrite.backend.call('echo', 'ok').then((value) => {
    assert.strictEqual(value, 'ok');
    console.log('[ok] frontend parameter and backend client smoke test');
}).catch((error) => {
    console.error(error);
    process.exitCode = 1;
});
