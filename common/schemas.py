# schemas.py
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Literal

# 定义允许的取值，便于 IDE 自动补全和校验
CONTENT_TYPES = Literal["text", "formula", "table", "figure"]
LAYOUT_TYPES = Literal[
    "paragraph", "title", "caption", "header", "footer",
    "list", "code", "display_formula", "inline_formula",
    "table", "figure" # 🌟移除了 "formula_recovered"
]


@dataclass
class Provenance:
    """全链路血统溯源：精确定位每一块数据的诞生与修改"""
    detector: str = "unknown"   # 谁框出来的？(ocr, layout, ocr_recovered)
    recognizer: str = "unknown" # 谁识别的？(ocr, formula_rec)
    modifiers: List[str] = field(default_factory=list)  # 被谁改过？(e.g., ["regex_fixed", "mbr_merged"])


@dataclass
class LayoutInfo:
    """强类型的版面布局元数据，告别无脑 dict，享受 IDE 自动补全"""
    line_id: int = -1
    paragraph_id: int = -1
    reading_order: int = -1
    is_new_paragraph: bool = False
    is_display_formula: bool = False
    align: str = "left"          # left, center, right
    indent: float = 0.0          # 缩进量


@dataclass
class Block:
    id: int = -1

    # 维度1：内容类型 (物质属性) -> text, formula, table
    content_type: CONTENT_TYPES = "text"  # type: ignore

    # 维度2：版面类型 (排版属性) -> paragraph, title, caption, code, display_formula, list, header, footer, table
    layout_type: LAYOUT_TYPES = "paragraph"  # type: ignore

    # 统一坐标: [xmin, ymin, xmax, ymax] (浮点数)
    bbox: List[float] = field(default_factory=list)

    # 内容 (文本字符串或 LaTeX 公式)
    content: str = ""
    score: float = 1.0

    # 溯源信息
    provenance: Provenance = field(default_factory=Provenance)

    # 排版元数据
    layout_info: LayoutInfo = field(default_factory=LayoutInfo)

    # 仅保留极其罕见的、临时的杂项数据（例如原始 cls_id, source 等）
    metadata: Dict[str, Any] = field(default_factory=dict)

    # ==========================================
    # 🌟 只读属性 (Getters) - 用于条件判断
    # ==========================================
    @property
    def is_text(self) -> bool:
        return self.content_type == "text"

    @property
    def is_formula(self) -> bool:
        return self.content_type == "formula"

    @property
    def is_display_formula(self) -> bool:
        return self.layout_type == "display_formula"

    @property
    def is_inline_formula(self) -> bool:
        return self.layout_type == "inline_formula"

    @property
    def is_paragraph(self) -> bool:
        return self.layout_type == "paragraph"

    @property
    def is_formula_recovered(self) -> bool:
        # 🌟 统一生命周期：不再通过 layout_type 判断，而是通过血统溯源判断
        return self.provenance.detector == "ocr_recovered"

    @property
    def is_code(self) -> bool:
        return self.layout_type == "code"

    # ==========================================
    # 🌟 领域状态流转方法 (Verbs) - 规范各 Stage 行为
    # ==========================================

    def mark_as_code(self):
        self.layout_type = "code"

    def upgrade_to_display_formula(self):
        self.layout_type = "display_formula"

    def update_bbox(self, new_bbox: List[float], reason: str = None):
        self.bbox = [float(x) for x in new_bbox]
        if reason:
            self.provenance.modifiers.append(reason)

    def update_content(self, new_content: str, modifier_label: str):
        if self.content != new_content:
            self.content = new_content
            self.provenance.modifiers.append(modifier_label)

    def set_global_id(self, global_id: int):
        self.id = global_id

    # ==========================================
    # 🌟 序列化与反序列化
    # ==========================================
    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict):
        """支持深度反序列化，从 JSON 还原所有嵌套对象"""
        data = data.copy()

        # 🌟 【新增逻辑】向下兼容历史旧数据：自动执行生命周期流转
        if data.get("layout_type") == "formula_recovered":
            data["layout_type"] = "inline_formula"
            if "provenance" not in data:
                data["provenance"] = {}
            data["provenance"]["detector"] = "ocr_recovered"

        prov_data = data.pop("provenance", {}) or {}
        layout_data = data.pop("layout_info", {}) or {}

        valid_keys = cls.__dataclass_fields__.keys()
        filtered_data = {k: v for k, v in data.items() if k in valid_keys}

        block = cls(**filtered_data)

        prov_keys = Provenance.__dataclass_fields__.keys()
        block.provenance = Provenance(**{k: v for k, v in prov_data.items() if k in prov_keys})

        layout_keys = LayoutInfo.__dataclass_fields__.keys()
        block.layout_info = LayoutInfo(**{k: v for k, v in layout_data.items() if k in layout_keys})

        return block