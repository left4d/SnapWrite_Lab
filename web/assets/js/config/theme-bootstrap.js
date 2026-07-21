(function themeBootstrap() {
    "use strict";
    try {
        const raw = localStorage.getItem("handwrite.theme.v2");
        const saved = raw ? JSON.parse(raw) : null;
        const mode = saved && saved.mode ? saved.mode : "light";
        const systemDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
        const scheme = mode === "system" ? (systemDark ? "dark" : "light") : mode;
        document.documentElement.dataset.colorScheme = scheme;
        document.documentElement.dataset.theme = scheme;
        if (saved && saved.tokens) {
            Object.keys(saved.tokens).forEach((name) => {
                document.documentElement.style.setProperty(name, saved.tokens[name]);
            });
        }
    } catch (error) {
        document.documentElement.dataset.colorScheme = "light";
        document.documentElement.dataset.theme = "light";
    }
})();
