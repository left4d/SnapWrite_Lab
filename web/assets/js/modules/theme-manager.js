(function registerThemeManager(global) {
    "use strict";

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    const STORAGE_KEY = "handwrite.theme.v2";
    const DEFAULT_STATE = { preset: "sage", mode: "light", custom: null };

    const PRESETS = {
        sage: {
            label: "雾松绿",
            light: { bg: "#f4f6f2", surface: "#ffffff", accent: "#78916c" },
            dark:  { bg: "#171b18", surface: "#222824", accent: "#91ad82" }
        },
        blue: {
            label: "云端蓝",
            light: { bg: "#f4f7fc", surface: "#ffffff", accent: "#5b7cfa" },
            dark:  { bg: "#111722", surface: "#1a2230", accent: "#75a7ff" }
        },
        sand: {
            label: "暖砂金",
            light: { bg: "#f7f3ec", surface: "#fffdf9", accent: "#b7793f" },
            dark:  { bg: "#1c1814", surface: "#28221c", accent: "#d39a62" }
        },
        rose: {
            label: "柔雾玫瑰",
            light: { bg: "#fbf5f7", surface: "#ffffff", accent: "#c45f7c" },
            dark:  { bg: "#1c1519", surface: "#291f24", accent: "#dd829c" }
        },
        graphite: {
            label: "石墨灰",
            light: { bg: "#f2f4f7", surface: "#ffffff", accent: "#667085" },
            dark:  { bg: "#15171a", surface: "#22252a", accent: "#8d99aa" }
        },
        violet: {
            label: "暮光紫",
            light: { bg: "#f7f5fb", surface: "#ffffff", accent: "#8b6ccf" },
            dark:  { bg: "#191620", surface: "#26212f", accent: "#aa8be8" }
        },
        teal: {
            label: "海盐青",
            light: { bg: "#f0f8f7", surface: "#ffffff", accent: "#2f8f83" },
            dark:  { bg: "#101b1a", surface: "#192827", accent: "#58b8aa" }
        },
        orange: {
            label: "落日橙",
            light: { bg: "#fbf5ef", surface: "#fffdf9", accent: "#d66a32" },
            dark:  { bg: "#1d1713", surface: "#2b211b", accent: "#ed8b55" }
        }
    };

    function normalizeHex(value, fallback) {
        const text = String(value || "").trim();
        const short = /^#([0-9a-f]{3})$/i.exec(text);
        if (short) return "#" + short[1].split("").map((char) => char + char).join("").toLowerCase();
        const full = /^#([0-9a-f]{6})$/i.exec(text);
        return full ? "#" + full[1].toLowerCase() : fallback;
    }

    function hexToRgb(hex) {
        const value = normalizeHex(hex, "#000000").slice(1);
        return {
            r: parseInt(value.slice(0, 2), 16),
            g: parseInt(value.slice(2, 4), 16),
            b: parseInt(value.slice(4, 6), 16)
        };
    }

    function rgbToHex(rgb) {
        const channel = (value) => Math.max(0, Math.min(255, Math.round(value))).toString(16).padStart(2, "0");
        return "#" + channel(rgb.r) + channel(rgb.g) + channel(rgb.b);
    }

    function mix(first, second, amount) {
        const a = typeof first === "string" ? hexToRgb(first) : first;
        const b = typeof second === "string" ? hexToRgb(second) : second;
        const ratio = Math.max(0, Math.min(1, amount));
        return rgbToHex({
            r: a.r + (b.r - a.r) * ratio,
            g: a.g + (b.g - a.g) * ratio,
            b: a.b + (b.b - a.b) * ratio
        });
    }

    function relativeLuminance(hex) {
        const rgb = hexToRgb(hex);
        const values = [rgb.r, rgb.g, rgb.b].map((channel) => {
            const normalized = channel / 255;
            return normalized <= 0.04045 ? normalized / 12.92 : Math.pow((normalized + 0.055) / 1.055, 2.4);
        });
        return 0.2126 * values[0] + 0.7152 * values[1] + 0.0722 * values[2];
    }

    function contrastRatio(first, second) {
        const lighter = Math.max(relativeLuminance(first), relativeLuminance(second));
        const darker = Math.min(relativeLuminance(first), relativeLuminance(second));
        return (lighter + 0.05) / (darker + 0.05);
    }

    function bestTextColor(background) {
        const dark = "#111827";
        const light = "#ffffff";
        return contrastRatio(background, dark) >= contrastRatio(background, light) ? dark : light;
    }

    function rgbString(hex) {
        const rgb = hexToRgb(hex);
        return `${rgb.r} ${rgb.g} ${rgb.b}`;
    }

    function resolveScheme(mode) {
        if (mode === "system") {
            return global.matchMedia && global.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
        }
        return mode === "dark" ? "dark" : "light";
    }

    function deriveTokens(palette, scheme) {
        const isDark = scheme === "dark";
        const bg = normalizeHex(palette.bg, isDark ? "#15171a" : "#f4f6f2");
        const surface = normalizeHex(palette.surface, isDark ? "#22252a" : "#ffffff");
        const accent = normalizeHex(palette.accent, isDark ? "#75a7ff" : "#5b7cfa");
        const text = isDark ? mix(surface, "#ffffff", 0.91) : mix(surface, "#0f172a", 0.91);
        const textMuted = isDark ? mix(text, bg, 0.34) : mix(text, bg, 0.34);
        const textSubtle = isDark ? mix(text, bg, 0.52) : mix(text, bg, 0.55);
        const surfaceMuted = isDark ? mix(surface, "#ffffff", 0.035) : mix(surface, bg, 0.42);
        const surfaceRaised = isDark ? mix(surface, "#ffffff", 0.085) : mix(surface, bg, 0.68);
        const sidebar = isDark ? mix(bg, accent, 0.055) : mix(bg, accent, 0.065);
        const inputBg = isDark ? mix(surface, "#000000", 0.16) : mix(surface, bg, 0.24);
        const accentHover = isDark ? mix(accent, "#ffffff", 0.12) : mix(accent, "#000000", 0.12);
        const codeBg = isDark ? mix(surface, accent, 0.09) : mix(surface, accent, 0.10);
        const scrollbar = isDark ? mix(surface, text, 0.25) : mix(bg, text, 0.20);
        const shadow = isDark ? "0 0 0" : "26 34 45";
        const onAccent = bestTextColor(accent);

        return {
            "--app-bg": bg,
            "--app-bg-rgb": rgbString(bg),
            "--app-surface": surface,
            "--app-surface-rgb": rgbString(surface),
            "--app-surface-muted": surfaceMuted,
            "--app-surface-raised": surfaceRaised,
            "--app-sidebar": sidebar,
            "--app-input-bg": inputBg,
            "--app-text": text,
            "--app-text-rgb": rgbString(text),
            "--app-text-muted": textMuted,
            "--app-text-subtle": textSubtle,
            "--app-border": `rgb(${rgbString(text)} / ${isDark ? "0.105" : "0.10"})`,
            "--app-border-strong": `rgb(${rgbString(text)} / ${isDark ? "0.18" : "0.17"})`,
            "--app-accent": accent,
            "--app-accent-rgb": rgbString(accent),
            "--app-accent-hover": accentHover,
            "--app-accent-soft": `rgb(${rgbString(accent)} / ${isDark ? "0.20" : "0.16"})`,
            "--app-accent-softer": `rgb(${rgbString(accent)} / ${isDark ? "0.11" : "0.09"})`,
            "--app-on-accent": onAccent,
            "--app-focus": `rgb(${rgbString(accent)} / 0.34)`,
            "--app-shadow-rgb": shadow,
            "--app-overlay": isDark ? "rgb(0 0 0 / 0.62)" : "rgb(16 24 40 / 0.45)",
            "--app-code-bg": codeBg,
            "--app-scrollbar": scrollbar
        };
    }

    function readState() {
        try {
            const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
            if (!saved || !PRESETS[saved.preset] && saved.preset !== "custom") return { ...DEFAULT_STATE };
            return {
                preset: saved.preset || DEFAULT_STATE.preset,
                mode: ["system", "light", "dark"].includes(saved.mode) ? saved.mode : DEFAULT_STATE.mode,
                custom: saved.custom || null
            };
        } catch (error) {
            return { ...DEFAULT_STATE };
        }
    }

    function initThemeManager() {
        const root = document.documentElement;
        const presetButtons = Array.from(document.querySelectorAll("[data-theme-preset]"));
        const modeButtons = Array.from(document.querySelectorAll("[data-theme-mode]"));
        const resetButton = document.getElementById("theme-reset");
        const status = document.getElementById("theme-status");
        const pickers = {
            bg: document.getElementById("picker-bg"),
            surface: document.getElementById("picker-surface"),
            accent: document.getElementById("picker-accent")
        };
        const previews = {
            bg: document.getElementById("preview-bg"),
            surface: document.getElementById("preview-surface"),
            accent: document.getElementById("preview-accent")
        };

        if (!presetButtons.length || !pickers.bg || !pickers.surface || !pickers.accent) return;

        let state = readState();
        const systemMedia = global.matchMedia ? global.matchMedia("(prefers-color-scheme: dark)") : null;

        function paletteForState(scheme) {
            if (state.preset === "custom" && state.custom && state.custom[scheme]) {
                return state.custom[scheme];
            }
            const family = PRESETS[state.preset] || PRESETS.sage;
            return family[scheme];
        }

        function currentLabel() {
            return state.preset === "custom" ? "自定义" : (PRESETS[state.preset] || PRESETS.sage).label;
        }

        function save(tokens) {
            try {
                localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...state, tokens }));
            } catch (error) {
                // 存储不可用时仍保持当前会话主题。
            }
        }

        function syncControls(palette, scheme) {
            modeButtons.forEach((button) => {
                const active = button.dataset.themeMode === state.mode;
                button.classList.toggle("is-active", active);
                button.setAttribute("aria-checked", String(active));
            });
            presetButtons.forEach((button) => {
                const active = button.dataset.themePreset === state.preset;
                button.classList.toggle("is-active", active);
                button.setAttribute("aria-pressed", String(active));
            });
            Object.keys(pickers).forEach((key) => {
                pickers[key].value = palette[key];
                previews[key].style.backgroundColor = palette[key];
            });
            if (status) {
                const modeLabel = state.mode === "system" ? `跟随系统（当前${scheme === "dark" ? "深色" : "浅色"}）` : (scheme === "dark" ? "深色" : "浅色");
                status.textContent = `当前主题：${currentLabel()} · ${modeLabel}`;
            }
        }

        function apply() {
            const scheme = resolveScheme(state.mode);
            const palette = paletteForState(scheme);
            const tokens = deriveTokens(palette, scheme);
            root.dataset.colorScheme = scheme;
            root.dataset.theme = scheme;
            root.dataset.themePreset = state.preset;
            Object.keys(tokens).forEach((name) => root.style.setProperty(name, tokens[name]));
            syncControls(palette, scheme);
            save(tokens);
        }

        presetButtons.forEach((button) => {
            button.addEventListener("click", () => {
                state.preset = button.dataset.themePreset;
                apply();
            });
        });

        modeButtons.forEach((button) => {
            button.addEventListener("click", () => {
                state.mode = button.dataset.themeMode;
                apply();
            });
        });

        function updateCustom() {
            const scheme = resolveScheme(state.mode);
            const existing = state.custom || {
                light: { ...PRESETS.sage.light },
                dark: { ...PRESETS.sage.dark }
            };
            existing[scheme] = {
                bg: normalizeHex(pickers.bg.value, PRESETS.sage[scheme].bg),
                surface: normalizeHex(pickers.surface.value, PRESETS.sage[scheme].surface),
                accent: normalizeHex(pickers.accent.value, PRESETS.sage[scheme].accent)
            };
            state.custom = existing;
            state.preset = "custom";
            apply();
        }

        Object.values(pickers).forEach((picker) => picker.addEventListener("input", updateCustom));

        if (resetButton) {
            resetButton.addEventListener("click", () => {
                state = { ...DEFAULT_STATE };
                apply();
            });
        }

        if (systemMedia) {
            const onSystemChange = () => { if (state.mode === "system") apply(); };
            if (typeof systemMedia.addEventListener === "function") systemMedia.addEventListener("change", onSystemChange);
            else if (typeof systemMedia.addListener === "function") systemMedia.addListener(onSystemChange);
        }

        apply();
    }

    app.modules.initThemeManager = initThemeManager;
})(window);
