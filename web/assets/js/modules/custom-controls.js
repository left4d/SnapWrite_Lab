(function registerCustomControls(global) {
    'use strict';

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    const enhancedSelects = new WeakMap();
    const enhancedColors = new WeakMap();
    let activeSelect = null;
    let activeColor = null;
    let globalListenersInstalled = false;

    function clamp(value, min, max) {
        return Math.min(max, Math.max(min, value));
    }

    function emit(element, type) {
        element.dispatchEvent(new Event(type, { bubbles: true }));
    }

    function installGlobalListeners() {
        if (globalListenersInstalled) return;
        globalListenersInstalled = true;

        document.addEventListener('pointerdown', (event) => {
            if (activeSelect) {
                const insideSelect = activeSelect.shell.contains(event.target)
                    || (activeSelect.menu && activeSelect.menu.contains(event.target));
                if (!insideSelect) closeSelect();
            }
            if (activeColor) {
                const insideColor = activeColor.trigger.contains(event.target)
                    || (activeColor.panel && activeColor.panel.contains(event.target));
                if (!insideColor) closeColorPicker(true);
            }
        }, true);

        document.addEventListener('keydown', (event) => {
            if (event.key !== 'Escape') return;
            if (activeSelect) {
                event.preventDefault();
                closeSelect(true);
            }
            if (activeColor) {
                event.preventDefault();
                closeColorPicker(true);
            }
        });

        global.addEventListener('resize', () => {
            if (activeSelect) positionSelectMenu(activeSelect);
            if (activeColor) positionColorPanel(activeColor);
        });

        document.addEventListener('scroll', () => {
            if (activeSelect) positionSelectMenu(activeSelect);
            if (activeColor) positionColorPanel(activeColor);
        }, true);
    }

    // ---------------------------------------------------------------------
    // Custom select
    // ---------------------------------------------------------------------
    function selectWidth(select) {
        if (select.classList.contains('w-full')) return '100%';
        const widthClass = Array.from(select.classList).find((name) => /^w-\d+$/.test(name));
        if (widthClass) {
            const units = Number(widthClass.slice(2));
            if (Number.isFinite(units)) return `${units * 0.25}rem`;
        }
        const width = select.getBoundingClientRect().width;
        return width > 0 ? `${width}px` : '100%';
    }

    function syncSelect(state) {
        const option = state.select.options[state.select.selectedIndex];
        state.label.textContent = option ? option.textContent : '请选择';
        state.trigger.disabled = state.select.disabled;
        state.trigger.setAttribute('aria-disabled', String(state.select.disabled));
        state.trigger.title = option ? option.textContent : '';
        if (state.menu) rebuildSelectMenu(state);
    }

    function selectableOptions(select) {
        return Array.from(select.options).filter((option) => !option.disabled);
    }

    function selectedSelectableIndex(state) {
        const options = selectableOptions(state.select);
        const current = state.select.options[state.select.selectedIndex];
        return Math.max(0, options.indexOf(current));
    }

    function chooseOption(state, option, focusTrigger = true) {
        if (!option || option.disabled) return;
        state.select.value = option.value;
        emit(state.select, 'input');
        emit(state.select, 'change');
        syncSelect(state);
        closeSelect(focusTrigger);
    }

    function moveActiveOption(state, delta, absolute = null) {
        const items = Array.from(state.menu.querySelectorAll('[data-option-index]'));
        if (!items.length) return;
        let index = items.findIndex((item) => item.classList.contains('is-active'));
        if (absolute !== null) index = absolute;
        else index = index < 0 ? 0 : clamp(index + delta, 0, items.length - 1);
        items.forEach((item, itemIndex) => item.classList.toggle('is-active', itemIndex === index));
        items[index].scrollIntoView({ block: 'nearest' });
    }

    function rebuildSelectMenu(state) {
        if (!state.menu) return;
        state.menu.replaceChildren();
        const selectedOption = state.select.options[state.select.selectedIndex];
        let selectableIndex = 0;

        Array.from(state.select.children).forEach((node) => {
            if (node.tagName === 'OPTGROUP') {
                const heading = document.createElement('div');
                heading.className = 'custom-select-group';
                heading.textContent = node.label;
                state.menu.appendChild(heading);
                Array.from(node.children).forEach((option) => appendOption(option));
            } else if (node.tagName === 'OPTION') {
                appendOption(node);
            }
        });

        function appendOption(option) {
            const item = document.createElement('button');
            item.type = 'button';
            item.className = 'menu-item custom-select-option';
            item.textContent = option.textContent;
            item.disabled = option.disabled;
            item.setAttribute('role', 'option');
            item.setAttribute('aria-selected', String(option === selectedOption));
            if (!option.disabled) {
                item.dataset.optionIndex = String(selectableIndex++);
                item.classList.toggle('is-selected', option === selectedOption);
                item.classList.toggle('is-active', option === selectedOption);
                item.addEventListener('click', () => chooseOption(state, option));
                item.addEventListener('pointerenter', () => {
                    state.menu.querySelectorAll('.is-active').forEach((element) => element.classList.remove('is-active'));
                    item.classList.add('is-active');
                });
            }
            state.menu.appendChild(item);
        }
    }

    function positionSelectMenu(state) {
        if (!state || !state.menu) return;
        const rect = state.trigger.getBoundingClientRect();
        const margin = 8;
        const availableBelow = global.innerHeight - rect.bottom - margin;
        const availableAbove = rect.top - margin;
        const openAbove = availableBelow < 180 && availableAbove > availableBelow;
        state.menu.style.left = `${Math.round(rect.left)}px`;
        state.menu.style.width = `${Math.max(rect.width, 150)}px`;
        state.menu.style.maxHeight = `${Math.max(110, Math.min(300, openAbove ? availableAbove : availableBelow))}px`;
        state.menu.style.top = openAbove ? 'auto' : `${Math.round(rect.bottom + 6)}px`;
        state.menu.style.bottom = openAbove ? `${Math.round(global.innerHeight - rect.top + 6)}px` : 'auto';
    }

    function openSelect(state) {
        if (state.select.disabled) return;
        if (activeSelect && activeSelect !== state) closeSelect();
        if (activeColor) closeColorPicker();
        const menu = document.createElement('div');
        menu.className = 'custom-select-menu';
        menu.setAttribute('role', 'listbox');
        menu.id = `${state.select.id || 'select'}-custom-menu`;
        state.menu = menu;
        state.trigger.setAttribute('aria-expanded', 'true');
        state.trigger.setAttribute('aria-controls', menu.id);
        rebuildSelectMenu(state);
        document.body.appendChild(menu);
        activeSelect = state;
        positionSelectMenu(state);
        const selected = menu.querySelector('.is-selected');
        if (selected) selected.scrollIntoView({ block: 'nearest' });
    }

    function closeSelect(focusTrigger = false) {
        if (!activeSelect) return;
        const state = activeSelect;
        activeSelect = null;
        state.trigger.setAttribute('aria-expanded', 'false');
        state.trigger.removeAttribute('aria-controls');
        if (state.menu) state.menu.remove();
        state.menu = null;
        if (focusTrigger) state.trigger.focus();
    }

    function enhanceSelect(select) {
        if (enhancedSelects.has(select) || select.multiple || Number(select.size) > 1) return;

        const shell = document.createElement('div');
        shell.className = 'custom-select-shell';
        shell.style.width = selectWidth(select);
        if (select.classList.contains('select-xs')) shell.classList.add('is-xs');
        else if (select.classList.contains('select-sm')) shell.classList.add('is-sm');

        const trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.className = 'custom-select-trigger';
        trigger.setAttribute('aria-haspopup', 'listbox');
        trigger.setAttribute('aria-expanded', 'false');

        const label = document.createElement('span');
        label.className = 'custom-select-label';
        const arrow = document.createElement('span');
        arrow.className = 'custom-select-arrow';
        arrow.setAttribute('aria-hidden', 'true');
        trigger.append(label, arrow);

        select.parentNode.insertBefore(shell, select);
        shell.append(select, trigger);
        select.classList.add('native-control-proxy');
        select.tabIndex = -1;
        select.setAttribute('aria-hidden', 'true');

        const state = { select, shell, trigger, label, menu: null, observer: null };
        enhancedSelects.set(select, state);

        trigger.addEventListener('click', () => {
            if (activeSelect === state) closeSelect();
            else openSelect(state);
        });

        trigger.addEventListener('keydown', (event) => {
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                event.preventDefault();
                if (activeSelect !== state) openSelect(state);
                moveActiveOption(state, event.key === 'ArrowDown' ? 1 : -1);
            } else if (event.key === 'Home' && activeSelect === state) {
                event.preventDefault();
                moveActiveOption(state, 0, 0);
            } else if (event.key === 'End' && activeSelect === state) {
                event.preventDefault();
                const count = state.menu.querySelectorAll('[data-option-index]').length;
                moveActiveOption(state, 0, Math.max(0, count - 1));
            } else if ((event.key === 'Enter' || event.key === ' ') && activeSelect === state) {
                event.preventDefault();
                const active = state.menu.querySelector('.custom-select-option.is-active');
                if (active) {
                    const options = selectableOptions(select);
                    chooseOption(state, options[Number(active.dataset.optionIndex)]);
                }
            }
        });

        select.addEventListener('input', () => syncSelect(state));
        select.addEventListener('change', () => syncSelect(state));
        state.observer = new MutationObserver(() => syncSelect(state));
        state.observer.observe(select, { childList: true, subtree: true, characterData: true, attributes: true });
        syncSelect(state);
    }

    // ---------------------------------------------------------------------
    // Custom color picker
    // ---------------------------------------------------------------------
    function normalizeHex(value) {
        const match = /^#?([0-9a-f]{6})$/i.exec(String(value || '').trim());
        return match ? `#${match[1].toLowerCase()}` : '#000000';
    }

    function hexToRgb(hex) {
        const value = normalizeHex(hex).slice(1);
        return {
            r: parseInt(value.slice(0, 2), 16),
            g: parseInt(value.slice(2, 4), 16),
            b: parseInt(value.slice(4, 6), 16),
        };
    }

    function rgbToHex(r, g, b) {
        const channel = (value) => clamp(Math.round(Number(value) || 0), 0, 255).toString(16).padStart(2, '0');
        return `#${channel(r)}${channel(g)}${channel(b)}`;
    }

    function rgbToHsv(r, g, b) {
        r /= 255; g /= 255; b /= 255;
        const max = Math.max(r, g, b);
        const min = Math.min(r, g, b);
        const delta = max - min;
        let h = 0;
        if (delta) {
            if (max === r) h = 60 * (((g - b) / delta) % 6);
            else if (max === g) h = 60 * ((b - r) / delta + 2);
            else h = 60 * ((r - g) / delta + 4);
        }
        if (h < 0) h += 360;
        return { h, s: max === 0 ? 0 : delta / max, v: max };
    }

    function hsvToRgb(h, s, v) {
        const c = v * s;
        const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
        const m = v - c;
        let rgb;
        if (h < 60) rgb = [c, x, 0];
        else if (h < 120) rgb = [x, c, 0];
        else if (h < 180) rgb = [0, c, x];
        else if (h < 240) rgb = [0, x, c];
        else if (h < 300) rgb = [x, 0, c];
        else rgb = [c, 0, x];
        return {
            r: Math.round((rgb[0] + m) * 255),
            g: Math.round((rgb[1] + m) * 255),
            b: Math.round((rgb[2] + m) * 255),
        };
    }

    function syncColorTrigger(state) {
        const finalColor = state.input.dataset.finalColor || state.input.value;
        const transparent = finalColor === 'transparent';
        state.trigger.classList.toggle('is-transparent', transparent);
        state.trigger.style.setProperty('--custom-color', transparent ? '#ffffff' : normalizeHex(state.input.value));
        state.trigger.setAttribute('aria-label', `${state.input.getAttribute('aria-label') || '选择颜色'}：${finalColor}`);
    }

// ✨ 修改：增加 fromPointer 参数
    function applyColor(state, hex, final = false, fromPointer = false) {
        const normalized = normalizeHex(hex);
        if (state.input.value !== normalized) state.input.value = normalized;
        emit(state.input, 'input');
        if (final) emit(state.input, 'change');
        syncColorTrigger(state);
        // ✨ 修改：将 fromPointer 传递给 updateColorPanel
        if (activeColor === state) updateColorPanel(state, fromPointer);
    }

    function makeNumberField(labelText, className) {
        const label = document.createElement('label');
        label.className = 'custom-color-number-field';
        const input = document.createElement('input');
        input.type = 'number';
        input.min = '0';
        input.max = '255';
        input.className = className;
        const caption = document.createElement('span');
        caption.textContent = labelText;
        label.append(input, caption);
        return { label, input };
    }

    function createColorPanel(state) {
        const panel = document.createElement('div');
        panel.className = 'custom-color-panel';
        panel.setAttribute('role', 'dialog');
        panel.setAttribute('aria-label', '颜色选择器');

        const sv = document.createElement('div');
        sv.className = 'custom-color-sv';
        const svThumb = document.createElement('span');
        svThumb.className = 'custom-color-thumb';
        sv.appendChild(svThumb);

        const hue = document.createElement('div');
        hue.className = 'custom-color-hue';
        const hueThumb = document.createElement('span');
        hueThumb.className = 'custom-color-hue-thumb';
        hue.appendChild(hueThumb);

        const row = document.createElement('div');
        row.className = 'custom-color-value-row';
        const swatch = document.createElement('span');
        swatch.className = 'custom-color-current';
        const hex = document.createElement('input');
        hex.className = 'custom-color-hex';
        hex.type = 'text';
        hex.maxLength = 7;
        hex.spellcheck = false;
        hex.setAttribute('aria-label', '十六进制颜色');
        row.append(swatch, hex);

        const rgbRow = document.createElement('div');
        rgbRow.className = 'custom-color-rgb-row';
        const red = makeNumberField('R', 'custom-color-r');
        const green = makeNumberField('G', 'custom-color-g');
        const blue = makeNumberField('B', 'custom-color-b');
        rgbRow.append(red.label, green.label, blue.label);

        const footer = document.createElement('div');
        footer.className = 'custom-color-footer';
        const hint = document.createElement('span');
        hint.textContent = '拖动色板精确取色';
        const done = document.createElement('button');
        done.type = 'button';
        done.className = 'custom-color-done';
        done.textContent = '完成';
        footer.append(hint, done);

        panel.append(sv, hue, row, rgbRow, footer);
        state.panel = panel;
        state.sv = sv;
        state.svThumb = svThumb;
        state.hue = hue;
        state.hueThumb = hueThumb;
        state.swatch = swatch;
        state.hex = hex;
        state.r = red.input;
        state.g = green.input;
        state.b = blue.input;
        const initialRgb = hexToRgb(state.input.value);
        state.hsv = rgbToHsv(initialRgb.r, initialRgb.g, initialRgb.b);

        function updateFromPointer(event, target, kind, final = false) {
            const rect = target.getBoundingClientRect();
            const x = clamp(event.clientX - rect.left, 0, rect.width);
            const y = clamp(event.clientY - rect.top, 0, rect.height);
            if (kind === 'sv') {
                state.hsv.s = rect.width ? x / rect.width : 0;
                state.hsv.v = rect.height ? 1 - y / rect.height : 0;
            } else {
                state.hsv.h = rect.width ? x / rect.width * 360 : 0;
            }
            const rgb = hsvToRgb(state.hsv.h, state.hsv.s, state.hsv.v);
            // ✨ 修改：在最后加一个 true 参数，代表这是由指针拖动引发的
            applyColor(state, rgbToHex(rgb.r, rgb.g, rgb.b), final, true);
        }

        function bindTrack(target, kind) {
            target.addEventListener('pointerdown', (event) => {
                event.preventDefault();
                target.setPointerCapture(event.pointerId);
                updateFromPointer(event, target, kind);
            });
            target.addEventListener('pointermove', (event) => {
                if (target.hasPointerCapture(event.pointerId)) updateFromPointer(event, target, kind);
            });
            target.addEventListener('pointerup', (event) => {
                if (target.hasPointerCapture(event.pointerId)) {
                    updateFromPointer(event, target, kind, true);
                    target.releasePointerCapture(event.pointerId);
                }
            });
        }

        bindTrack(sv, 'sv');
        bindTrack(hue, 'hue');

        hex.addEventListener('change', () => applyColor(state, hex.value, true));
        [state.r, state.g, state.b].forEach((field) => {
            field.addEventListener('change', () => {
                applyColor(state, rgbToHex(state.r.value, state.g.value, state.b.value), true);
            });
        });
        done.addEventListener('click', () => closeColorPicker(true));
        return panel;
    }

// ✨ 修改：接收 fromPointer 参数
    function updateColorPanel(state, fromPointer = false) {
        if (!state.panel) return;
        const rgb = hexToRgb(state.input.value);
        
        // ✨ 修改：只有当颜色是由外部（比如输入框）改变时，才重新计算 HSV
        // 如果是鼠标拖动滑块导致的，保留当前的 state.hsv 内部状态
        if (!fromPointer) {
            state.hsv = rgbToHsv(rgb.r, rgb.g, rgb.b);
        }
        
        const hex = normalizeHex(state.input.value);
        state.sv.style.backgroundColor = `hsl(${state.hsv.h} 100% 50%)`;
        state.svThumb.style.left = `${state.hsv.s * 100}%`;
        state.svThumb.style.top = `${(1 - state.hsv.v) * 100}%`;
        state.hueThumb.style.left = `${state.hsv.h / 360 * 100}%`;
        state.swatch.style.background = hex;
        state.hex.value = hex;
        state.r.value = String(rgb.r);
        state.g.value = String(rgb.g);
        state.b.value = String(rgb.b);
    }

    function positionColorPanel(state) {
        if (!state || !state.panel) return;
        const rect = state.trigger.getBoundingClientRect();
        const panelWidth = 276;
        const panelHeight = state.panel.offsetHeight || 360;
        const margin = 10;
        let left = rect.left;
        if (left + panelWidth > global.innerWidth - margin) left = global.innerWidth - panelWidth - margin;
        left = Math.max(margin, left);
        let top = rect.bottom + 8;
        if (top + panelHeight > global.innerHeight - margin && rect.top > panelHeight + margin) {
            top = rect.top - panelHeight - 8;
        }
        state.panel.style.left = `${Math.round(left)}px`;
        state.panel.style.top = `${Math.max(margin, Math.round(top))}px`;
    }

    function openColorPicker(state) {
        if (activeColor && activeColor !== state) closeColorPicker();
        if (activeSelect) closeSelect();
        if (!state.panel) createColorPanel(state);
        document.body.appendChild(state.panel);
        activeColor = state;
        state.trigger.setAttribute('aria-expanded', 'true');
        updateColorPanel(state);
        requestAnimationFrame(() => positionColorPanel(state));
    }

    function closeColorPicker(focusTrigger = false) {
        if (!activeColor) return;
        const state = activeColor;
        activeColor = null;
        state.trigger.setAttribute('aria-expanded', 'false');
        if (state.panel) state.panel.remove();
        if (focusTrigger) state.trigger.focus();
    }

    function enhanceColorInput(input) {
        if (enhancedColors.has(input)) return;
        const host = input.parentElement;
        if (!host) return;

        const compact = !host.classList.contains('theme-color-field');
        const trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.className = `custom-color-trigger ${compact ? 'is-compact' : 'is-field'}`;
        trigger.setAttribute('aria-haspopup', 'dialog');
        trigger.setAttribute('aria-expanded', 'false');
        trigger.innerHTML = '<span class="custom-color-trigger-swatch" aria-hidden="true"></span>';

        if (compact) {
            const decorative = input.previousElementSibling;
            if (decorative) decorative.classList.add('custom-color-original-visual');
        }

        input.classList.add('native-color-proxy');
        input.tabIndex = -1;
        input.setAttribute('aria-hidden', 'true');
        input.insertAdjacentElement('beforebegin', trigger);

        const state = { input, trigger, panel: null, observer: null };
        enhancedColors.set(input, state);
        trigger.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            if (activeColor === state) closeColorPicker();
            else openColorPicker(state);
        });
        if (host.tagName === 'LABEL') {
            host.addEventListener('click', (event) => {
                if (event.target.closest && event.target.closest('.custom-color-trigger')) return;
                event.preventDefault();
                openColorPicker(state);
            });
        }
        input.addEventListener('click', (event) => event.preventDefault());
        input.addEventListener('input', () => syncColorTrigger(state));
        input.addEventListener('change', () => syncColorTrigger(state));
        state.observer = new MutationObserver(() => syncColorTrigger(state));
        state.observer.observe(input, { attributes: true, attributeFilter: ['value', 'data-final-color'] });
        syncColorTrigger(state);
    }

    function initCustomControls() {
        installGlobalListeners();
        document.querySelectorAll('select').forEach(enhanceSelect);
        document.querySelectorAll('input[type="color"]').forEach(enhanceColorInput);

        const observer = new MutationObserver((records) => {
            records.forEach((record) => {
                record.addedNodes.forEach((node) => {
                    if (!(node instanceof Element)) return;
                    if (node.matches('select')) enhanceSelect(node);
                    if (node.matches('input[type="color"]')) enhanceColorInput(node);
                    node.querySelectorAll('select').forEach(enhanceSelect);
                    node.querySelectorAll('input[type="color"]').forEach(enhanceColorInput);
                });
            });
        });
        observer.observe(document.body, { childList: true, subtree: true });
    }

    app.modules.initCustomControls = initCustomControls;
})(window);
