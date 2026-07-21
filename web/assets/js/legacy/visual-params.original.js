/**
 * 负责动态加载字体数据与颜色选取的联动逻辑
 */
document.addEventListener('DOMContentLoaded', () => {
    // ==========================================
    // 1. 监听 Python 引擎就绪，动态请求字体列表
    // ==========================================
    window.addEventListener('pywebviewready', async () => {
        try {
            const response = await window.pywebview.api.get_init_data();
            if (response.status === 'success') {
                const fontSelect = document.getElementById('param-font-file');
                if (fontSelect) {
                    fontSelect.innerHTML = ''; // 清空预设选项
                    response.fonts.forEach(font => {
                        const option = document.createElement('option');
                        option.value = font.path;
                        option.textContent = font.name;
                        fontSelect.appendChild(option);
                    });
                }
            }
        } catch (error) {
            console.error("加载字体列表失败:", error);
        }
    });

    // ==========================================
    // 2. 颜色按钮联动逻辑 (给按钮加上高亮环，并记录选中的颜色)
    // ==========================================
    function setupColorGroup(groupId) {
        // 通过父容器查找对应的原生 input(取色器)
        const customPicker = document.getElementById(`param-${groupId}-custom`);
        if (!customPicker) return;

        // 获取该组内所有带 data-color 的按钮
        const btns = customPicker.closest('.flex').querySelectorAll('button[data-color]');

        // 我们给 customPicker 这个 DOM 挂载一个自定义属性来保存最终要发给 Python 的颜色
        // 初始值设为第一个按钮的值
        if (btns.length > 0) {
            customPicker.dataset.finalColor = btns[0].dataset.color;
        }

        const updateHighlight = (selectedBtn) => {
            btns.forEach(b => {
                b.classList.remove('ring-2', 'ring-sage', 'ring-offset-2', 'border-transparent');
                if (!b.classList.contains('bg-black') && !b.classList.contains('bg-[#1e3a8a]') && !b.classList.contains('bg-[#7f1d1d]')) {
                    b.classList.add('border', 'border-gray-200'); // 浅色按钮恢复边框
                }
            });
            if (selectedBtn) {
                selectedBtn.classList.add('ring-2', 'ring-sage', 'ring-offset-2');
                selectedBtn.classList.remove('border', 'border-gray-200');
            }
        };

        // 监听按钮点击
        btns.forEach(btn => {
            btn.addEventListener('click', () => {
                updateHighlight(btn);
                const color = btn.dataset.color;
                customPicker.dataset.finalColor = color; // 更新最终颜色
                // 如果选的不是透明色，同步到原生拾色器上
                if (color !== 'transparent') customPicker.value = color;
            });
        });

        // 监听原生拾色器变动
        customPicker.addEventListener('input', (e) => {
            updateHighlight(null); // 清除所有按钮的高亮
            customPicker.dataset.finalColor = e.target.value; // 更新为自定义颜色
        });
    }

    setupColorGroup('ink-color');
    setupColorGroup('bg-color');
});