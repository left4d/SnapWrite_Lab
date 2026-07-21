(function initTerminalLink(global) {
    "use strict";

    // ========== 1. 终端日志接收（供 Python 调用，支持颜色等级） ==========
    // 修改为支持 level，并保留对旧调用（只传 message）的兼容
    global.updateTerminal = function(message, level = 'info') {
        const terminal = document.getElementById('terminal-output');
        if (!terminal) return;

        if (terminal.innerText.trim() === '等待任务开始……') {
            terminal.innerText = '';
        }

        const line = document.createElement('div');
        line.textContent = message;

        // 根据等级设置颜色
        const colors = {
            info: '#d4d4d4',      // 浅灰
            success: '#69db7c',   // 绿色
            warning: '#ffd43b',   // 黄色
            error: '#ff6b6b'      // 红色
        };
        line.style.color = colors[level] || colors.info;

        terminal.appendChild(line);
        terminal.scrollTop = terminal.scrollHeight;
    };

    // ========== 2. 页面导航按钮绑定（保留原功能） ==========
    function openPage(name) {
        const navButton = document.querySelector(`[data-page-target="${name}"]`);
        if (navButton) navButton.click();
    }

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.modules = app.modules || {};
    app.modules.initTerminalLink = function() {
        const executeButton = document.getElementById("btn-execute-ocr");
        const backButton = document.getElementById("btn-back-home");

        if (executeButton) {
            executeButton.addEventListener("click", () => {
                // 这里可以额外触发 OCR 任务（目前只做跳转）
                openPage("terminal");
            });
        }
        if (backButton) {
            backButton.addEventListener("click", () => openPage("home"));
        }

        console.log("终端模块已就绪（含日志接收与导航绑定）");
    };

})(window);