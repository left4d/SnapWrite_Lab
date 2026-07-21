# text_fixer.py
import re
import unicodedata

# ==========================================
# 🌟 全局 OCR 静态错题本 (不断积累补充)
# ==========================================

OCR_FORMULA_REGEX = [
    # 基础字符修复
    (r"\\!=", "="),
    (r"=\\!", "="),
    (r"\\=", r"\\\\ ="),
    (r"\\\+", "+"),
    (r"\\-", "-"),
    (r"\{=\\ m m\}", r"{=\\  m}"),

    # 灵活处理断裂的函数名
    (r"s\s*i\s*n", "sin"),
    (r"c\s*o\s*s", "cos"),
    (r"t\s*a\s*n", "tan"),
    (r"l\s*o\s*g", "log"),

    # 清理 OCR 幻觉产生的特殊噪点符号
    (r"\\sharp\\sharp\\natural\\,", ""),
    (r"\\sharp", ""),
    (r"\\natural", ""),
    (r"\\flat", ""),
    (r"\\(?:sharp|natural|flat)(?:\\,)*", ""),

    # ==========================
    # ⚠️ 核心修复：LaTeX 命令替换必须使用双反斜杠 r"\\"
    # ==========================
    # 1. 常见希腊字母断裂与幻觉
    (r"\\a\s*l\s*p\s*h\s*a", r"\\alpha"),
    (r"\\b\s*e\s*t\s*a", r"\\beta"),
    (r"\\g\s*a\s*m\s*m\s*a", r"\\gamma"),
    (r"\\d\s*e\s*l\s*t\s*a", r"\\delta"),
    (r"\\t\s*h\s*e\s*t\s*a", r"\\theta"),

    # 2. 核心数学操作符与微积分符号
    (r"\\f\s*r\s*a\s*c", r"\\frac"),
    (r"\\i\s*n\s*t", r"\\int"),
    (r"\\s\s*u\s*m", r"\\sum"),
    (r"\\p\s*r\s*o\s*d", r"\\prod"),
    (r"\\l\s*i\s*m", r"\\lim"),

    # 3. 上标度数错误 (经常把圆圈识别成字母 o )
    (r"\^\{*[oO]\}(?!\w)", r"^{\\circ}"),

    # 4. 向量与箭头误判
    (r"\\vee(?![A-Za-z])", r"\\vec"),
    (r"\\right\s*arrow", r"\\rightarrow"),

    # ==========================
    # 5. 修复紧贴变量的希腊字母 (如 \pif 变成 \pi f)
    # ==========================
    (r"\\p\s*i(?=[a-zA-Z])", r"\\pi "),
    (r"\\m\s*u(?=[a-zA-Z])", r"\\mu "),

# ==========================
    # 6. 清理 OCR 产生的外框幻觉 (解除渲染引擎维度灾难)
    # ==========================
    # 暴力脱去 \boxed{} 的外壳，将其中的核心公式内容提取出来
    (r"\\boxed\s*\{([^}]+)\}", r"\1"),

    # ==========================
    # 7. 严重幻觉乱码清理 (针对 Nougat/Mathpix 的 text 幻觉)
    # ==========================
    # 致命错误修复：清理 \text{\} 防止斜杠转义导致大括号不闭合
    (r"\\text\s*\{\s*\\+\s*\}", ""),

    # 清理无意义的 texttext 堆叠
    (r"(?<!\\)texttext", ""),

    # 清理 \text*~g 这类非法的带星号命令
    (r"\\text\*~[a-zA-Z]", ""),

    # 会将 {\sf m a_{n}} 完美剥离为 m a_{n}
    (r"\{\s*\\(?:sf|bf|rm|it)\s+([^}]+)\}", r"\1"),
    (r"\\+\s*!", ""),

    # ==========================
    # 8. 针对物理公式排版崩溃的强效修复
    # ==========================
    # 修复 \pif (直接捕获 \pi 后面紧跟的任何英文字母，强行在中间加空格)
    (r"\\pi([a-zA-Z])", r"\\pi \1"),

    (r"\\\^", "^"),  # 兜底清理其他残留的非法 \^

    # 清理残余的 mathrm 幻觉乱码 (例如 _mathrm v 或者 mathrm\frac)
    (r"_{0,1}mathrm(?=\\)", ""),

    # 修复包含空换行符的大括号 {\\}，它会破坏单行公式的括号平衡
    (r"\{\s*\\\\+\s*\}", ""),

# 🌟 新增：修复 OCR 漏掉换行斜杠导致孤立大写字母变成非法命令（例如 \F 修复为 \\ F）
    # 注意：正则表达式中 \b 确保只匹配孤立的大写字母，不会误伤 \Omega、\Phi 等合法命令
    (r"(?<!\\)\\([A-Z])(?=\s*=)", r"\\\\ \1"),

    # ==========================
    # 9. 针对长箭头、连续空格和分号的严重幻觉 (Token Loop)
    # ==========================
    # 清理连续的 \;\;\;
    (r'(?:\\;){3,}', r''),

    # 清理连续的 quad 或 \quad (例如 \quad quad quad)
    (r'(?:\\?quad\s*){3,}', r''),

    # 清理连续的分号 ;;;;;
    (r';{3,}', r''),

    # 清理连续的逗号 ,,,,,
    (r',{3,}', r''),

    # 清除上述垃圾后，如果导致 \xrightarrow 内部变空，将其安全降级为普通 \rightarrow
    (r'\\xrightarrow\s*\{\s*\}\^\{\s*\}', r'\\rightarrow'),
    (r'\\xrightarrow\s*\{\s*\}', r'\\rightarrow'),

    (r'\\end\{[a-zA-Z]+\}\}', r'\\end{aligned}'),

    # ==========================
    # 🌟 新增：将需要宏包支持的 operatorname 降级为基础的 mathrm，防止 MathJax 报错
    # ==========================
    (r"\\operatorname\s*\{([^}]+)\}", r"\\mathrm{\1}"),
]

OCR_TEXT_REGEX = [
    (r"①", "1"),
    (r"②", "2"),
    (r"③", "3"),
    (r"④", "4"),
    (r"⑤", "5"),
    (r"⑥", "6"),
    (r"⑦", "7"),
    (r"⑧", "8"),
    (r"⑨", "9"),
    (r"⑩", "10"),
    (r"\\rightarrow", ""),
    (r"\\{rightarrow}", ""),
    (r"\\{nrightarrow}", ""),
]


def apply_text_regex(text):
    """
    专门对普通文本应用正则错题本替换
    """
    if not text or not isinstance(text, str):
        return text

    for pattern, repl in OCR_TEXT_REGEX:
        text = re.sub(pattern, repl, text)

    return text


def fix_latex_ocr_errors(latex):
    """
    全方位修复 OCR 识别导致的 LaTeX 公式语法错误
    """
    latex = unicodedata.normalize('NFKC', latex)
    if not latex:
        return ""

    # 暴力剥离识别溢出产生的外围中文与 $ 符号
    if latex.count('$') >= 2:
        match = re.search(r'\$(.+)\$', latex, re.DOTALL)
        if match:
            latex = match.group(1).strip()
    else:
        latex = re.sub(r'[\u4e00-\u9fa5。，！？、：；（）\s]+$', '', latex)

    # 第一步：公式专属静态字典极速替换
    for pattern, repl in OCR_FORMULA_REGEX:
        latex = re.sub(pattern, repl, latex)

    # 第二步：正则模式修复
    # 1. 处理下标重影
    latex = re.sub(r'([A-Za-z])__([A-Za-z])\{([A-Za-z0-9]+)\}', r'\1_{\3}', latex)
    # 2. 连续下标 __ 修改为 _
    latex = re.sub(r'(?<!\\)_{2,}', '_', latex)
    # 3. 连续上标 ^^ 修改为 ^
    latex = re.sub(r'(?<!\\)\^{2,}', '^', latex)
    # 4. 删除空下标 _
    latex = re.sub(r'(?<!\\)_(?=[^A-Za-z0-9{]|$)', '', latex)
    # 5. 合并连续的 \!
    latex = re.sub(r'(?:\\!\s*){2,}', r'\\!', latex)
    # 6. 删除多余的反斜杠+空格+字母
    latex = re.sub(r'(?<!\\)\\\s+([A-Za-z])(?![A-Za-z])', r'\1', latex)

    # 7. 删除不匹配的 \left \right
    if latex.count(r'\left') != latex.count(r'\right'):
        latex = latex.replace(r'\left', '')
        latex = latex.replace(r'\right', '')

    # 8. 修复不匹配的 { }
    count_left = latex.count('{')
    count_right = latex.count('}')
    if count_left > count_right:
        latex += '}' * (count_left - count_right)
    elif count_right > count_left:
        diff = count_right - count_left
        latex = latex[::-1].replace('}', '', diff)[::-1]

    # 9. 清理无意义的空大括号组合
    latex = re.sub(r'\{\s*=\s*\\[ ,!]\s*\}', '{=}', latex)

    # 10. OCR 连续重影修复
    latex = re.sub(r'(?<![A-Za-z])([A-Za-z])\s+\1(?=\s*(?:\\|}|]|,|;|$))', r'\1', latex)
    latex = re.sub(r'([=+\-*/,(])\s*([A-Za-z])\s+\2(?=\s*(?:\\|}|]|,|;|[=+\-*/)]|$))', r'\1 \2', latex)

    # 11. 脱去印刷体与各种粗体格式符号
    latex = re.sub(r'\\math(?:bf|rm|it|sf|tt|bb|cal|frak|scr)\{([^}]+)\}', r' \1', latex)
    latex = re.sub(r'\\(?:boldsymbol|pmb|textbf)\{([^}]+)\}', r' \1', latex)
    latex = re.sub(r'\{\s*(?:\\[;,!]\s*|[;,]\s*)+\}', '{}', latex)

    return latex


def clean_formula_string(raw_formula):
    """
    清洗并修复 OCR 公式，去除多余占位符与尾部反斜杠
    """
    if not raw_formula:
        return ""
    clean_formula = fix_latex_ocr_errors(raw_formula)
    clean_formula = re.sub(r'(?:\\[! ]|\s|\\)+$', '', clean_formula)
    return clean_formula


def math_text_parser_check(latex):
    """
    对 LaTeX 做保守的基础结构检查。
    注意：\\ 在 aligned、array、matrix、cases 等环境中是合法换行。
    """
    if not latex or not latex.strip():
        return False
    if latex.count('{') != latex.count('}'):
        return False
    if re.search(r'(?<!\\)\\(?:\s|$)', latex):
        return False
    if latex.count(r'\left') != latex.count(r'\right'):
        return False
    if re.search(r'(?<!\\)\\[A-Z](?=\s*=)', latex):
        return False
    return True

def repair_latex(latex, level=1):
    """
    按指定强度修复 LaTeX。
    不能全局压缩反斜杠，因为 \\ 是多行公式的合法换行。
    """
    if not latex:
        return ""

    repaired = fix_latex_ocr_errors(latex)
    repaired = re.sub(r'(?:\\[! ]|\s|\\)+$', '', repaired)

    if level >= 2:
        repaired = re.sub(r'\s+', ' ', repaired).strip()
        left = repaired.count('{')
        right = repaired.count('}')
        if left > right:
            repaired += '}' * (left - right)

    return repaired

