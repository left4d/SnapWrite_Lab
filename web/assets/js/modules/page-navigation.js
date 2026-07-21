(function registerPageNavigation(global) {
    "use strict";

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    function initPageNavigation() {
        const navButtons = Array.from(document.querySelectorAll("[data-page-target]"));
        const pages = Array.from(document.querySelectorAll("[data-page-panel]"));

        if (!navButtons.length || !pages.length) {
            return;
        }

        function activatePage(pageName) {
            navButtons.forEach((button) => {
                const isActive = button.dataset.pageTarget === pageName;
                button.classList.toggle("is-active", isActive);

                if (isActive) {
                    button.setAttribute("aria-current", "page");
                } else {
                    button.removeAttribute("aria-current");
                }
            });

            pages.forEach((page) => {
                const isActive = page.dataset.pagePanel === pageName;
                page.classList.toggle("is-active", isActive);
                page.setAttribute("aria-hidden", String(!isActive));
                page.inert = !isActive;
            });
        }

        navButtons.forEach((button) => {
            button.addEventListener("click", () => {
                activatePage(button.dataset.pageTarget);
            });
        });

        activatePage("home");
    }

    app.modules.initPageNavigation = initPageNavigation;
})(window);
