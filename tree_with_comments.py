#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
from pathlib import Path

# ---------- 在这里自定义文件注释映射 ----------
# 键：文件名（支持后缀或全名），值：注释内容
# 例如 'style.css' : '# CSS 入口，仅包含 @import'
COMMENT_MAP = {
    'style.css': '# CSS 入口，仅包含 @import',
    'main.js': '# 主入口脚本',
    # 你可以继续添加其他文件的注释
    # 'README.md': '# 项目说明',
    # 'index.html': '# 主页面',
}


# 如果希望用更精确的路径匹配（如 assets/js/main.js），
# 可以在键里写完整相对路径，但注意扫描时需要用相对路径来匹配。
# 也可以改用后缀匹配，下面函数里会实现灵活匹配。
# -----------------------------------------------

def get_comment(rel_path, filename):
    """返回匹配的注释，优先精确匹配 rel_path，然后匹配 filename"""
    # 精确匹配完整相对路径
    if rel_path in COMMENT_MAP:
        return COMMENT_MAP[rel_path]
    # 匹配文件名
    if filename in COMMENT_MAP:
        return COMMENT_MAP[filename]
    # 匹配后缀（例如 '.css'）
    ext = os.path.splitext(filename)[1]
    if ext and ext in COMMENT_MAP:
        return COMMENT_MAP[ext]
    return None


def generate_tree(root_dir, prefix='', is_last=True, rel_path=''):
    """
    递归生成目录树文本
    root_dir  : 当前要列出的目录路径（绝对或相对）
    prefix    : 当前层级的缩进前缀（含之前的线条）
    is_last   : 当前条目是否是其父目录的最后一个
    rel_path  : 相对于根目录的路径（用于注释匹配）
    """
    # 获取当前目录下的所有条目，并排序（目录在前，文件在后，字母序）
    entries = []
    try:
        with os.scandir(root_dir) as it:
            for entry in it:
                entries.append(entry)
    except PermissionError:
        return [f"{prefix}└── [权限不足]"]

    # 排序：目录优先，然后按名称字母排序
    entries.sort(key=lambda e: (not e.is_dir(), e.name.lower()))

    lines = []
    for idx, entry in enumerate(entries):
        is_last_entry = (idx == len(entries) - 1)
        # 当前条目在树中的符号
        connector = '└── ' if is_last_entry else '├── '
        # 当前行前缀（包括父级的缩进）
        current_prefix = prefix + ('    ' if is_last else '│   ')

        # 构建相对路径（用于注释匹配）
        child_rel = os.path.join(rel_path, entry.name) if rel_path else entry.name

        # 如果是目录
        if entry.is_dir():
            # 目录本身行
            line = prefix + connector + entry.name
            lines.append(line)
            # 递归进入子目录，注意缩进
            child_lines = generate_tree(entry.path, current_prefix, is_last_entry, child_rel)
            lines.extend(child_lines)
        else:
            # 文件
            comment = get_comment(child_rel, entry.name)
            comment_str = f'  {comment}' if comment else ''
            line = prefix + connector + entry.name + comment_str
            lines.append(line)

    return lines


def main():
    if len(sys.argv) > 1:
        root = sys.argv[1]
    else:
        root = '.'  # 默认当前目录

    root_path = Path(root).resolve()
    if not root_path.is_dir():
        print(f"错误：'{root}' 不是有效的目录", file=sys.stderr)
        sys.exit(1)

    # 打印根目录名（作为第一行）
    print(f".  # {root_path.name}")  # 或者直接打印 "."
    # 生成子内容
    lines = generate_tree(str(root_path), '', True, '')
    for line in lines:
        print(line)


if __name__ == '__main__':
    main()