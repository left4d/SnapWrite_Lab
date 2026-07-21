(function registerVisualParams(global) {
    'use strict';

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    function initVisualParams() {
        async function loadFonts() {
            const api = global.pywebview && global.pywebview.api;
            if (!api || typeof api.get_init_data !== 'function') return;
            try {
                const response = await api.get_init_data();
                const fontSelect = document.getElementById('param-font-file');
                if (!fontSelect || !response || response.status !== 'success') return;
                fontSelect.replaceChildren();
                (response.fonts || []).forEach((font) => {
                    const option = document.createElement('option');
                    option.value = font.path;
                    option.textContent = font.name;
                    fontSelect.appendChild(option);
                });
            } catch (error) {
                console.error('加载字体列表失败:', error);
            }
        }

        function setupColorGroup(groupId) {
            const customPicker = document.getElementById(`param-${groupId}-custom`);
            const container = customPicker && customPicker.closest('.flex');
            if (!customPicker || !container) return;
            const buttons = Array.from(container.querySelectorAll('button[data-color]'));
            if (!customPicker.dataset.finalColor && buttons.length) {
                customPicker.dataset.finalColor = buttons[0].dataset.color;
            }

            function updateHighlight(selectedButton) {
                buttons.forEach((button) => {
                    button.classList.remove('ring-2', 'ring-sage', 'ring-offset-2', 'border-transparent');
                    button.classList.add('border', 'border-gray-200');
                });
                if (selectedButton) {
                    selectedButton.classList.add('ring-2', 'ring-sage', 'ring-offset-2');
                    selectedButton.classList.remove('border', 'border-gray-200');
                }
            }

            buttons.forEach((button) => {
                button.addEventListener('click', () => {
                    const color = button.dataset.color;
                    updateHighlight(button);
                    customPicker.dataset.finalColor = color;
                    if (color !== 'transparent') customPicker.value = color;
                });
            });

            customPicker.addEventListener('input', (event) => {
                updateHighlight(null);
                customPicker.dataset.finalColor = event.target.value;
            });
        }

        setupColorGroup('ink-color');
        setupColorGroup('bg-color');
        global.addEventListener('pywebviewready', loadFonts, { once: true });
        if (global.pywebview && global.pywebview.api) loadFonts();
    }

    app.modules.initVisualParams = initVisualParams;
})(window);
