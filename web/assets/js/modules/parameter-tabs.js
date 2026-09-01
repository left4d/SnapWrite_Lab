(function registerParameterTabs(global) {
    "use strict";

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    function initParameterTabs() {
        const container = document.getElementById("parameterCards");

        if (!container) {
            return;
        }

        const tabs = Array.from(container.querySelectorAll(".parameter-tab"));
        const cards = Array.from(container.querySelectorAll(".folder-card"));
        let activeIndex = 0;

        function activateCard(nextIndex, options) {
            const settings = options || {};

            if (nextIndex < 0 || nextIndex >= cards.length) {
                return;
            }

            activeIndex = nextIndex;

            cards.forEach((card, index) => {
                card.classList.remove("card--before", "card--current", "card--after");

                if (index < activeIndex) {
                    card.classList.add("card--before");
                } else if (index > activeIndex) {
                    card.classList.add("card--after");
                } else {
                    card.classList.add("card--current");
                }

                const isActive = index === activeIndex;
                card.setAttribute("aria-hidden", String(!isActive));
                card.inert = !isActive;
            });

            tabs.forEach((tab, index) => {
                const isActive = index === activeIndex;
                tab.classList.toggle("is-active", isActive);
                tab.setAttribute("aria-selected", String(isActive));
                const panel = cards[index];
                if (panel && !panel.id) panel.id = `parameter-panel-${index}`;
                if (panel) tab.setAttribute("aria-controls", panel.id);
                tab.tabIndex = isActive ? 0 : -1;
            });

            if (settings.focusTab) {
                tabs[activeIndex].focus();
            }
        }

        tabs.forEach((tab, index) => {
            tab.addEventListener("click", () => activateCard(index));

            tab.addEventListener("keydown", (event) => {
                let targetIndex = null;

                if (event.key === "ArrowRight") {
                    targetIndex = (activeIndex + 1) % tabs.length;
                } else if (event.key === "ArrowLeft") {
                    targetIndex = (activeIndex - 1 + tabs.length) % tabs.length;
                } else if (event.key === "Home") {
                    targetIndex = 0;
                } else if (event.key === "End") {
                    targetIndex = tabs.length - 1;
                }

                if (targetIndex !== null) {
                    event.preventDefault();
                    activateCard(targetIndex, { focusTab: true });
                }
            });
        });

        activateCard(0);
    }

    app.modules.initParameterTabs = initParameterTabs;
})(window);
