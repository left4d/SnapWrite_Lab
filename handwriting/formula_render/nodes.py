"""Math layout domain nodes."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, List, Tuple
import math

@dataclass(slots=True)
class MathNode:
    parent: Optional['MathGroup'] = None

    def collect_glyphs_and_lines(self, glyphs: List['Glyph'], lines: List['Line']):
        pass

    def translate(self, dx: float, dy: float):
        pass

    def get_bbox(self) -> Tuple[float, float, float, float]:
        return (0.0, 0.0, 0.0, 0.0)

    def resolve_layout(self):
        pass

    def do_layout(self, base_size: float):
        pass


@dataclass(slots=True)
class Glyph(MathNode):
    char: str = ""
    x: float = 0.0
    y: float = 0.0
    scale: float = 1.0
    rotation: float = 0.0

    def collect_glyphs_and_lines(self, glyphs: List['Glyph'], lines: List['Line']):
        glyphs.append(self)

    def translate(self, dx: float, dy: float):
        self.x += dx
        self.y += dy

    def get_bbox(self) -> Tuple[float, float, float, float]:
        width = 40.0 * self.scale
        height = 60.0 * self.scale
        return (self.x, self.y - height * 0.8, self.x + width, self.y + height * 0.2)

    def do_layout(self, base_size: float):
        large_ops = {'∫', '∑', '∏', '∮', '∬', '∭', '∲', '∳', '∪', '∩', '∫∫', '∫∫∫'}
        if self.char in large_ops:
            self.scale *= 1.8


@dataclass(slots=True)
class Line(MathNode):
    x: float = 0.0
    y: float = 0.0
    width: float = 0.0
    height: float = 0.0
    rotation: float = 0.0
    line_type: str = "generic"

    def collect_glyphs_and_lines(self, glyphs: List['Glyph'], lines: List['Line']):
        lines.append(self)

    def translate(self, dx: float, dy: float):
        self.x += dx
        self.y += dy

    def get_bbox(self) -> Tuple[float, float, float, float]:
        return (self.x, self.y, self.x + self.width, self.y + self.height)


@dataclass(slots=True)
class MathGroup(MathNode):
    children: List[MathNode] = field(default_factory=list)

    def add_child(self, child: MathNode):
        self.children.append(child)
        child.parent = self

    def collect_glyphs_and_lines(self, glyphs: List['Glyph'], lines: List['Line']):
        for child in self.children:
            child.collect_glyphs_and_lines(glyphs, lines)

    def translate(self, dx: float, dy: float):
        for child in self.children:
            child.translate(dx, dy)

    def replace_child(self, old_node: MathNode, new_node: MathNode) -> bool:
        if old_node in self.children:
            idx = self.children.index(old_node)
            self.children[idx] = new_node
            new_node.parent = self
            return True
        return False

    def get_bbox(self) -> Tuple[float, float, float, float]:
        if not self.children:
            return (0.0, 0.0, 0.0, 0.0)
        bboxes = [c.get_bbox() for c in self.children]
        x_min = min(b[0] for b in bboxes)
        y_min = min(b[1] for b in bboxes)
        x_max = max(b[2] for b in bboxes)
        y_max = max(b[3] for b in bboxes)
        return (x_min, y_min, x_max, y_max)

    def resolve_layout(self):
        for child in self.children:
            child.resolve_layout()

    def do_layout(self, base_size: float):
        for child in self.children:
            child.do_layout(base_size)


# ==========================================
# 1. 语义节点 (保持不变)
# ==========================================

@dataclass(slots=True)
class Fraction(MathGroup):
    numerator: Optional[MathNode] = None
    denominator: Optional[MathNode] = None
    bar: Optional[Line] = None

    def add_child(self, child: MathNode):
        MathGroup.add_child(self, child)

    def resolve_layout(self):
        MathGroup.resolve_layout(self)
        lines = [c for c in self.children if isinstance(c, Line)]
        if lines:
            self.bar = lines[0]
            self.bar.line_type = "fraction"
        blocks = [c for c in self.children if not isinstance(c, Line)]
        if len(blocks) >= 2:
            blocks.sort(key=lambda b: b.get_bbox()[1])
            self.numerator = blocks[0]
            self.denominator = blocks[-1]
        elif len(blocks) == 1:
            self.numerator = blocks[0]


@dataclass(slots=True)
class Root(MathGroup):
    root_type: str = "msqrt"
    body: Optional[MathNode] = None
    index: Optional[MathNode] = None
    bar: Optional[Line] = None
    surd: Optional[Glyph] = None

    def add_child(self, child: MathNode):
        MathGroup.add_child(self, child)

    def resolve_layout(self):
        MathGroup.resolve_layout(self)
        surd = None
        bar = None
        content = []
        for child in self.children:
            if isinstance(child, Glyph) and child.char == '√':
                surd = child
            elif isinstance(child, Line):
                bar = child
            else:
                content.append(child)
        self.surd = surd
        self.bar = bar
        if not content:
            return
        if self.root_type == 'msqrt':
            if len(content) == 1:
                self.body = content[0]
            else:
                group = MathGroup()
                for c in content:
                    group.add_child(c)
                self.body = group
        elif self.root_type == 'mroot':
            content.sort(key=lambda b: b.get_bbox()[1])
            self.index = content[0]
            if len(content) > 1:
                rest = content[1:]
                if len(rest) == 1:
                    self.body = rest[0]
                else:
                    group = MathGroup()
                    for c in rest:
                        group.add_child(c)
                    self.body = group

    def do_layout(self, base_size: float):
        for child in self.children:
            child.do_layout(base_size)
        if self.bar and self.surd:
            actual_font_size = base_size * self.surd.scale
            self.bar.y = self.surd.y - actual_font_size * 1
            connection_x = self.surd.x + actual_font_size * 0.50
            original_end_x = self.bar.x + self.bar.width
            self.bar.x = connection_x
            self.bar.width = max(1.0, original_end_x - connection_x)
        if self.index:
            avg_scale = 1.0
            if self.body:
                glyphs = []
                self.body.collect_glyphs_and_lines(glyphs, [])
                if glyphs:
                    avg_scale = sum(g.scale for g in glyphs) / len(glyphs)
            shift_up = base_size * avg_scale * 0.2
            shift_right = base_size * avg_scale * 0.2
            self.index.translate(dx=shift_right, dy=shift_up)


@dataclass(slots=True)
class Script(MathGroup):
    script_type: str = ""
    base: Optional[MathNode] = None
    subscript: Optional[MathNode] = None
    superscript: Optional[MathNode] = None

    def add_child(self, child: MathNode):
        MathGroup.add_child(self, child)

    def resolve_layout(self):
        MathGroup.resolve_layout(self)
        blocks = [c for c in self.children if not isinstance(c, Line)]
        if not blocks:
            return
        blocks.sort(key=lambda b: b.get_bbox()[0])
        self.base = blocks[0]
        remaining = blocks[1:]
        if not remaining:
            return
        base_bbox = self.base.get_bbox()
        base_center_y = (base_bbox[1] + base_bbox[3]) / 2.0
        for block in remaining:
            block_bbox = block.get_bbox()
            block_center_y = (block_bbox[1] + block_bbox[3]) / 2.0
            if block_center_y < base_center_y:
                self.superscript = block
            else:
                self.subscript = block
