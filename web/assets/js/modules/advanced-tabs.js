(function registerAdvancedTabs(global) {
    "use strict";

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    function initAdvancedTabs() {
        const tabs = Array.from(document.querySelectorAll("[data-advanced-target]"));
        const panels = Array.from(document.querySelectorAll("[data-advanced-panel]"));

        if (!tabs.length || !panels.length) {
            return;
        }

        function activatePanel(panelName, options) {
            const settings = options || {};

            tabs.forEach((tab) => {
                const isActive = tab.dataset.advancedTarget === panelName;
                tab.classList.toggle("is-active", isActive);
                tab.setAttribute("aria-selected", String(isActive));
                tab.tabIndex = isActive ? 0 : -1;

                if (isActive && settings.focusTab) {
                    tab.focus();
                }
            });

            panels.forEach((panel) => {
                const isActive = panel.dataset.advancedPanel === panelName;
                panel.classList.toggle("is-active", isActive);
                panel.setAttribute("aria-hidden", String(!isActive));
                panel.inert = !isActive;
            });
        }

        tabs.forEach((tab, index) => {
            tab.addEventListener("click", () => {
                activatePanel(tab.dataset.advancedTarget);
            });

            tab.addEventListener("keydown", (event) => {
                let nextIndex = null;

                if (event.key === "ArrowRight") {
                    nextIndex = (index + 1) % tabs.length;
                } else if (event.key === "ArrowLeft") {
                    nextIndex = (index - 1 + tabs.length) % tabs.length;
                }

                if (nextIndex !== null) {
                    event.preventDefault();
                    activatePanel(tabs[nextIndex].dataset.advancedTarget, { focusTab: true });
                }
            });
        });

        activatePanel("handwriting");
    }

    app.modules.initAdvancedTabs = initAdvancedTabs;
})(window);
