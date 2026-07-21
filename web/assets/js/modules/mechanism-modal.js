(function registerMechanismModal(global) {
    "use strict";

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    function initMechanismModal() {
        const modal = document.getElementById("mechanismModal");
        const modalTitle = document.getElementById("modal-title");
        const modalBody = document.getElementById("modal-body");
        const closeButton = modal && modal.querySelector("[data-modal-close]");
        const mechanismTexts = app.data && app.data.mechanismTexts;
        let lastFocusedElement = null;

        if (!modal || !modalTitle || !modalBody || !mechanismTexts) {
            return;
        }

        function closeModal() {
            modal.hidden = true;
            modal.setAttribute("aria-hidden", "true");
            document.body.style.overflow = "";

            if (lastFocusedElement && typeof lastFocusedElement.focus === "function") {
                lastFocusedElement.focus();
            }
            lastFocusedElement = null;
        }

        function openModal(title, content) {
            lastFocusedElement = document.activeElement;
            modalTitle.textContent = title;
            modalBody.innerHTML = content;
            modal.hidden = false;
            modal.setAttribute("aria-hidden", "false");
            document.body.style.overflow = "hidden";

            if (closeButton) {
                closeButton.focus();
            }
        }

        modal.addEventListener("click", (event) => {
            if (event.target === modal) {
                closeModal();
            }
        });

        if (closeButton) {
            closeButton.addEventListener("click", closeModal);
        }

        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && !modal.hidden) {
                closeModal();
            }
        });

        document.querySelectorAll("[data-modal-trigger]").forEach((button) => {
            button.addEventListener("click", () => {
                const content = mechanismTexts[button.dataset.modalTrigger];

                if (content) {
                    openModal(content.title, content.content);
                }
            });
        });
    }

    app.modules.initMechanismModal = initMechanismModal;
})(window);
