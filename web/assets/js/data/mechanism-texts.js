(function registerMechanismTexts(global) {
    "use strict";

    const app = global.HandwriteApp = global.HandwriteApp || {};
    app.data = app.data || {};

    app.data.mechanismTexts = {
        "delete-mechanism": {
            title: "🗂️ 批处理前图片整理机制",
            content: `
                <p class="mb-3 text-sm">该功能用于反复处理大量图片时快速整理所选目录，<strong>默认关闭</strong>，只有在高级配置中明确开启才会执行。</p>
                <ul class="list-disc pl-5 space-y-2 text-sm">
                    <li><strong>识别旧文件：</strong>目录顶层中形如 <code>1.png</code>、<code>2.png</code> 的数字 PNG 会被视为上一轮整理结果。</li>
                    <li><strong>先备份再整理：</strong>旧数字 PNG 和非数字命名的原图都会移动到 <code>del/source_cleanup-时间戳/</code>，不会直接永久删除。</li>
                    <li><strong>重新编号：</strong>其余 PNG/JPG/JPEG 会按修改时间排序，并正确转换为 <code>1.png</code>、<code>2.png</code>……</li>
                    <li><strong>安全保护：</strong>如果目录里只有数字 PNG，系统无法判断它们是不是原图，因此会自动跳过整理，避免误清理。</li>
                    <li><strong>关闭时：</strong>软件仅把图片复制到独立运行工作区，不会修改用户所选目录。</li>
                </ul>
                <p class="mt-4 text-xs text-gray-500">* 建议首次使用时先确认 <code>del/source_cleanup-*</code> 中的备份符合预期，再用于大批量重复任务。</p>
            `
        },
        "glyph-mechanism": {
            title: "🔤 多字形（变体）机制",
            content: `
                <p class="mb-3 text-sm">为了让同一字符拥有多种书写风格，软件引入了“主字体 + 多字形库”的扩展机制：</p>
                <ul class="list-disc pl-5 space-y-2 text-sm">
                    <li><strong>主字体：</strong>如 <code>Glyph_1.ttf</code>，包含大量中文、英文、符号，力求全覆盖。</li>
                    <li><strong>多字形文件夹：</strong>与主字体同名的文件夹（如 <code>Writer_1/</code>），内含若干 <code>MultyGlyph_*.ttf</code> 文件，每个只含少量字符（如部分英文和符号）。</li>
                    <li><strong>渲染规则：</strong>用户在主字体中选择字体后，若遇到某个字符在多字形文件中存在，系统会<strong>随机</strong>从主字体和所有匹配的多字形文件中选择一个来渲染该字符，从而实现同一字符的不同写法。</li>
                    <li><strong>扩展性：</strong>您可以自行编辑并放入新的 <code>.ttf</code> 文件（需符合命名规范），即可扩充多字形库，让手写效果更加丰富。</li>
                </ul>
                <p class="mt-4 text-xs text-gray-500">* 目录结构示例：<code>ttf_library/</code> 下放置 <code>Glyph_*.ttf</code> 及对应的 <code>Writer_*</code> 文件夹。</p>
            `
        },
        "parameter-mechanism": {
            title: "📐 页面参数换算机制",
            content: `
                <p class="mb-3 text-sm">创作大厅中的“排版”参数（字号、行距、留白、纸张宽高）在生成图片时会按照固定比例转换为实际像素值，目的是方便您对齐带横线背景纸的印刷版式。</p>
                <ul class="list-disc pl-5 space-y-2 text-sm">
                    <li><strong>字号、行距、留白（上、下、左、右）：</strong> 您在界面输入的值 × <strong>10</strong> ＝ 最终渲染图片中的真实像素大小。</li>
                    <li><strong>纸张宽度、纸张高度：</strong> 您在界面输入的值 × <strong>rate</strong> ＝ 最终输出图片的像素尺寸。<br>
                    <span class="text-xs text-gray-500">（rate 的值由“生成倍率”决定，例如 x2 → rate=2，x4 → rate=4）</span></li>
                </ul>
                <p class="mt-4 text-sm text-gray-600"><strong>设计目的：</strong> 当您需要将生成的无背景手写文字嵌入带有横线或网格的背景图片时，可以通过调整“留白”和“行距”精确控制文字在背景中的位置，使其与印刷线完美对齐。</p>
                <p class="mt-2 text-xs text-gray-500">* 例如：行距设为 20，则实际行高为 200px；纸张宽高设为 1600×350，若 rate=4，则输出图片为 6400×1400 像素。</p>
            `
        }

    };
})(window);
