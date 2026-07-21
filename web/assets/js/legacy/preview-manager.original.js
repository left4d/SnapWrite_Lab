/**
 * 预览区域管理器
 * 负责文件夹/页码的动态加载、图片渲染，以及鼠标滚轮无缝切换体验。
 */
document.addEventListener('DOMContentLoaded', () => {
    const folderSelect = document.getElementById('preview-folder-select');
    const pageSelect = document.getElementById('preview-page-select');
    const previewContainer = document.getElementById('preview-container');

    // ==========================================
    // 1. 核心渲染与数据加载逻辑
    // ==========================================

    // 渲染当前选中的图片 (改用异步 API 调用)
    const renderPreviewImage = async () => {
        const folder = folderSelect.value;
        const page = pageSelect.value;

        // 🌟 强化防错逻辑
        if (!folder || !page || page === "undefined" || page === "") {
            previewContainer.innerHTML = '（渲染的手写图片将显示在此处）';
            return;
        }

        // 提示用户正在加载（Base64 转换和传输可能需要十几毫秒）
        previewContainer.innerHTML = `<div class="text-sm font-bold text-gray-400 animate-pulse">正在加载图像数据...</div>`;

        try {
            // 通过 Python 后端直接读取图片的 Base64 数据，绕过本地相对路径限制
            const res = await window.pywebview.api.get_image_base64(folder, page);

            if (res.status === 'success') {
                previewContainer.innerHTML = `
                    <img src="${res.data}" class="object-contain w-full h-full p-2 drop-shadow-md transition-opacity duration-200" alt="手写预览图" onerror="this.parentElement.innerHTML='（图片渲染失败）'" />
                `;
            } else {
                console.warn("图片加载错误:", res.message);
                previewContainer.innerHTML = '（图片加载失败或不存在）';
            }
        } catch (error) {
            console.error("请求图片 Base64 失败:", error);
            previewContainer.innerHTML = '（核心引擎无响应，加载失败）';
        }
    };

    // 加载指定文件夹的页码
    const loadPages = async (folderName) => {
        if (!window.pywebview) return;
        if (!folderName) {
            pageSelect.innerHTML = '';
            renderPreviewImage();
            return;
        }

        const res = await window.pywebview.api.get_folder_pages(folderName);
        pageSelect.innerHTML = '';

        if (res.status === 'success' && res.pages && res.pages.length > 0) {
            res.pages.forEach(page => {
                const opt = document.createElement('option');
                opt.value = page;
                opt.textContent = page;
                pageSelect.appendChild(opt);
            });
            renderPreviewImage();
        } else {
            renderPreviewImage(); // 如果没页码，清空显示
        }
    };

    // 加载全部输出目录
    const loadFolders = async (selectFolder = null) => {
        if (!window.pywebview) return;
        const res = await window.pywebview.api.get_output_folders();
        folderSelect.innerHTML = '';

        if (res.status === 'success' && res.folders && res.folders.length > 0) {
            res.folders.forEach(folder => {
                const opt = document.createElement('option');
                opt.value = folder;
                opt.textContent = folder;
                folderSelect.appendChild(opt);
            });

            // 自动选中指定的文件夹，或者默认选第一个
            if (selectFolder && res.folders.includes(selectFolder)) {
                folderSelect.value = selectFolder;
            }
            await loadPages(folderSelect.value);
        } else {
            pageSelect.innerHTML = '';
            renderPreviewImage();
        }
    };

    // ==========================================
    // 2. 交互事件绑定
    // ==========================================

    // 监听下拉框变化
    folderSelect.addEventListener('change', () => loadPages(folderSelect.value));
    pageSelect.addEventListener('change', renderPreviewImage);

    // 🌟 核心 UX 优化：鼠标滚轮切换下拉框
    const bindWheelEvent = (selectElement) => {
        selectElement.addEventListener('wheel', (e) => {
            e.preventDefault(); // 阻止整个页面因为滚轮而上下滚动

            const maxIndex = selectElement.options.length - 1;
            if (maxIndex < 0) return;

            let currentIndex = selectElement.selectedIndex;

            // 滚轮向下滚动，且没到底部
            if (e.deltaY > 0 && currentIndex < maxIndex) {
                currentIndex++;
            }
            // 滚轮向上滚动，且没到顶部
            else if (e.deltaY < 0 && currentIndex > 0) {
                currentIndex--;
            }

            // 如果索引变了，强制触发 change 事件更新图片
            if (selectElement.selectedIndex !== currentIndex) {
                selectElement.selectedIndex = currentIndex;
                selectElement.dispatchEvent(new Event('change'));
            }
        });
    };

    bindWheelEvent(folderSelect);
    bindWheelEvent(pageSelect);

    // ==========================================
    // 3. 初始挂载与暴露全局刷新方法
    // ==========================================
    window.addEventListener('pywebviewready', () => loadFolders());

    // 暴露一个全局函数，供 generate-action.js 在单次生成完毕后调用
    window.refreshPreviewManager = (targetFolder = null) => {
        loadFolders(targetFolder);
    };
});