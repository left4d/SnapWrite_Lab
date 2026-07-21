(function registerPreviewManager(global) {
    'use strict';

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};

    function initPreviewManager() {
        const folderSelect = document.getElementById('preview-folder-select');
        const pageSelect = document.getElementById('preview-page-select');
        const previewContainer = document.getElementById('preview-container');
        // ✨ 新增：获取我们在 HTML 中修改的“预览区域”按钮
        const btnOpenPreview = document.getElementById('btn-open-preview');

        // ✨ 修改：确保新按钮存在，避免报错
        if (!folderSelect || !pageSelect || !previewContainer || !btnOpenPreview) return;

        const api = () => global.pywebview && global.pywebview.api;
        let currentPreview = null;

        function setPreviewAvailability(folder, page) {
            currentPreview = folder && page ? { folder, page } : null;
            
            // ✨ 修改：将状态管理转移到新按钮上
            btnOpenPreview.setAttribute('aria-disabled', String(!currentPreview));
            
            // 💡 视觉优化：如果没有可预览的图片，给按钮加上不可点击的视觉反馈
            if (!currentPreview) {
                btnOpenPreview.classList.add('opacity-50', 'cursor-not-allowed');
                btnOpenPreview.style.pointerEvents = 'none';
            } else {
                btnOpenPreview.classList.remove('opacity-50', 'cursor-not-allowed');
                btnOpenPreview.style.pointerEvents = 'auto';
            }
        }

        async function renderPreviewImage() {
            const folder = folderSelect.value;
            const page = pageSelect.value;
            if (!folder || !page || page === 'undefined') {
                setPreviewAvailability(null, null);
                previewContainer.textContent = '（渲染的手写图片将显示在此处）';
                return;
            }

            setPreviewAvailability(null, null);
            previewContainer.innerHTML = '<div class="text-sm font-bold text-gray-400 animate-pulse">正在加载图像数据...</div>';
            try {
                const backend = api();
                if (!backend) throw new Error('pywebview API 尚未就绪');
                const response = await backend.get_image_base64(folder, page);
                if (response && response.status === 'success') {
                    const image = document.createElement('img');
                    image.src = response.data;
                    image.className = 'object-contain w-full h-full p-2 drop-shadow-md transition-opacity duration-200';
                    image.alt = '手写预览图';
                    image.addEventListener('error', () => {
                        setPreviewAvailability(null, null);
                        previewContainer.textContent = '（图片渲染失败）';
                    }, { once: true });
                    setPreviewAvailability(folder, page);
                    previewContainer.replaceChildren(image);
                } else {
                    setPreviewAvailability(null, null);
                    previewContainer.textContent = '（图片加载失败或不存在）';
                }
            } catch (error) {
                console.error('请求图片 Base64 失败:', error);
                setPreviewAvailability(null, null);
                previewContainer.textContent = '（核心引擎无响应，加载失败）';
            }
        }

        async function loadPages(folderName) {
            const backend = api();
            pageSelect.replaceChildren();
            if (!backend || !folderName) {
                await renderPreviewImage();
                return;
            }

            const response = await backend.get_folder_pages(folderName);
            if (response && response.status === 'success' && Array.isArray(response.pages)) {
                response.pages.forEach((page) => {
                    const option = document.createElement('option');
                    option.value = page;
                    option.textContent = page;
                    pageSelect.appendChild(option);
                });
            }
            await renderPreviewImage();
        }

        async function loadFolders(selectFolder = null) {
            const backend = api();
            if (!backend) return;
            const response = await backend.get_output_folders();
            folderSelect.replaceChildren();

            if (response && response.status === 'success' && Array.isArray(response.folders)) {
                response.folders.forEach((folder) => {
                    const option = document.createElement('option');
                    option.value = folder;
                    option.textContent = folder;
                    folderSelect.appendChild(option);
                });
                if (selectFolder && response.folders.includes(selectFolder)) {
                    folderSelect.value = selectFolder;
                }
            }
            await loadPages(folderSelect.value);
        }
        function bindWheel(selectElement) {
            // ✨ 修改 1：将滚轮事件绑定到 select 的父级容器上
            // 这样即使原生的 select 被 custom-controls 隐藏并包裹，
            // 鼠标悬停在外层的可视区域上依然能捕获到滚轮动作
            const hitArea = selectElement.parentElement;
            
            hitArea.addEventListener('wheel', (event) => {
                event.preventDefault();
                const lastIndex = selectElement.options.length - 1;
                if (lastIndex < 0) return;
                
                const delta = event.deltaY > 0 ? 1 : -1;
                const nextIndex = Math.max(0, Math.min(lastIndex, selectElement.selectedIndex + delta));
                
                if (nextIndex !== selectElement.selectedIndex) {
                    selectElement.selectedIndex = nextIndex;
                    
                    // ✨ 修改 2：必须派发 input 和 change 冒泡事件
                    // custom-controls 是靠监听原生的这两个事件来更新 UI 面板文字的
                    selectElement.dispatchEvent(new Event('input', { bubbles: true }));
                    selectElement.dispatchEvent(new Event('change', { bubbles: true }));
                }
            }, { passive: false });
        }

        // ✨ 修改：原本绑定在 previewContainer 上的点击事件，现在绑定到 btnOpenPreview 上
        btnOpenPreview.addEventListener('click', async () => {
            if (!currentPreview) return;
            const backend = api();
            if (!backend || typeof backend.open_output_image !== 'function') return;
            try {
                const response = await backend.open_output_image(
                    currentPreview.folder,
                    currentPreview.page
                );
                if (!response || response.status !== 'success') {
                    const message = response && response.message ? response.message : '无法打开当前图片';
                    console.error(message);
                    if (typeof global.updateTerminal === 'function') {
                        global.updateTerminal(message, 'warning');
                    }
                }
            } catch (error) {
                console.error('打开预览图片失败:', error);
                if (typeof global.updateTerminal === 'function') {
                    global.updateTerminal(`打开预览图片失败：${error.message || error}`, 'warning');
                }
            }
        });

        folderSelect.addEventListener('change', () => loadPages(folderSelect.value));
        pageSelect.addEventListener('change', renderPreviewImage);
        bindWheel(folderSelect);
        bindWheel(pageSelect);

        global.refreshPreviewManager = loadFolders;
        global.addEventListener('pywebviewready', () => loadFolders(), { once: true });
        if (api()) loadFolders();
    }

    app.modules.initPreviewManager = initPreviewManager;
})(window);