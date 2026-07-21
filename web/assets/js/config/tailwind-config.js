(function configureTailwind(global) {
    "use strict";

    global.tailwind = global.tailwind || {};
    global.tailwind.config = {
        theme: {
            extend: {
                colors: {
                    // 让 Tailwind 类名直接映射到我们 JS 动态生成的 CSS 变量上
                    cream: "var(--app-bg)",           // 对应 bg-cream
                    sage: "var(--app-accent)",        // 对应 bg-sage, text-sage 等
                    "sage-hover": "var(--app-accent-hover)",
                    "text-main": "var(--app-text)",   // 主文本色
                    "card-bg": "var(--app-surface)"   // 卡片底色
                }
            }
        }
    };
})(window);