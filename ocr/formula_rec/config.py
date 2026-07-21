"""Configuration for layout/formula recognition."""
from __future__ import annotations
from common.common_utils import env_bool, env_float, env_int
from config.defaults import default_value


# ========================================================
# 速度优先配置
# ========================================================
# 默认策略：只使用 layout 模型给出的公式框，不再从 OCR JSON 二次回收公式框。
# 如确实需要 OCR 公式补召回，可临时设置：FORMULA_REC_USE_OCR_CANDIDATES=1


FORMULA_REC_VERBOSE_TIMING = env_bool("FORMULA_REC_VERBOSE_TIMING", False) # 随意，仅控制日志输出
# 速度优先：默认只使用 layout 公式框。需要补召回时设置 FORMULA_REC_USE_OCR_CANDIDATES=1。
FORMULA_REC_USE_OCR_CANDIDATES = env_bool("FORMULA_REC_USE_OCR_CANDIDATES", bool(default_value("formula_rec_use_ocr_candidates", True)))
FORMULA_REC_MAX_CANDIDATES = env_int("FORMULA_REC_MAX_CANDIDATES", 250)
FORMULA_REC_MIN_W = env_float("FORMULA_REC_MIN_W", 20.0)
FORMULA_REC_MIN_H = env_float("FORMULA_REC_MIN_H", 10.0)
FORMULA_REC_MIN_AREA = env_float("FORMULA_REC_MIN_AREA", 100.0)
FORMULA_REC_MAX_ASPECT = env_float("FORMULA_REC_MAX_ASPECT", 20.0)
FORMULA_REC_DEDUP_IOU = env_float("FORMULA_REC_DEDUP_IOU", 0.5)
FORMULA_REC_CROP_PAD = env_float("FORMULA_REC_CROP_PAD", float(default_value("formula_rec_crop_pad", 1.0)))
FORMULA_REC_OCR_MIN_FORMULA_SCORE = env_float("FORMULA_REC_OCR_MIN_FORMULA_SCORE", 25.0)
FORMULA_REC_OCR_TEXT_IOA_REJECT = env_float("FORMULA_REC_OCR_TEXT_IOA_REJECT", 0.72)
# layout text block 被判为公式候选时，允许内部带少量中文单位标注，例如“（单位：W）”。
FORMULA_REC_LAYOUT_TEXT_MATH_CHINESE_RATIO_MAX = env_float(
    "FORMULA_REC_LAYOUT_TEXT_MATH_CHINESE_RATIO_MAX", 0.40
)
# 公式识别失败/内容为空时，不输出空 formula。merge 阶段不应伪造公式内容。
FORMULA_REC_DROP_EMPTY_FORMULA_RESULTS = env_bool("FORMULA_REC_DROP_EMPTY_FORMULA_RESULTS", True)
# 速度优先：默认不做公式识别重试。需要兜底时可设置 FORMULA_REC_RETRY_ON_INVALID=1。
FORMULA_REC_RETRY_ON_INVALID = env_bool("FORMULA_REC_RETRY_ON_INVALID", bool(default_value("formula_rec_retry_on_invalid", False)))

# ========================================================
# 针对稀疏截图的 OCR 公式抢救参数 (独立隔离)
# ========================================================
# 垂直扩张倍数（原本是 0.4，太激进。积分号通常占两行字高，0.25 足够包络，且不易吃进上下行）
FORMULA_REC_RESCUE_EXPAND_Y = env_float("FORMULA_REC_RESCUE_EXPAND_Y", 0.25)
# 水平扩张倍数（原本是 0.3。公式两边一般较空，0.15 防边缘截断足矣，避免吃进旁边正文标点）
FORMULA_REC_RESCUE_EXPAND_X = env_float("FORMULA_REC_RESCUE_EXPAND_X", 0.15)
# 同行碎片合并的最大横向间距倍数（原本是 3.0，调小到 2.0，防止把相隔很远的无关字母强行连起来）
FORMULA_REC_RESCUE_GROUP_DIST = env_float("FORMULA_REC_RESCUE_GROUP_DIST", 2.0)

# 【核心去重隔离】抢救框专属的 NMS 判定阈值（比普通逻辑更严格，极易被干掉）
# 只要抢救框和已有高优框的 IOU 达到 0.3（普通是 0.5），就判定为重影并将其抛弃
FORMULA_REC_RESCUE_DEDUP_IOU = env_float("FORMULA_REC_RESCUE_DEDUP_IOU", 0.3)
# 只要抢救框有 50% 的面积被已有高优框包含（IOA），直接抛弃
FORMULA_REC_RESCUE_DEDUP_IOA = env_float("FORMULA_REC_RESCUE_DEDUP_IOA", 0.5)
# 低优先级纵向框若完整包住高优先级横向框且面积大很多，视为“外扩重影框”。
FORMULA_REC_RESCUE_CONTAINMENT_RATIO = env_float(
    "FORMULA_REC_RESCUE_CONTAINMENT_RATIO", 0.82
)
FORMULA_REC_RESCUE_MAX_AREA_MULTIPLE = env_float(
    "FORMULA_REC_RESCUE_MAX_AREA_MULTIPLE", 3.0
)

# 全局兜底只允许用于“公式占主导”的截图，避免把整页中文说明送入公式模型。
FORMULA_REC_GLOBAL_MAX_PROSE_BLOCK_RATIO = env_float(
    "FORMULA_REC_GLOBAL_MAX_PROSE_BLOCK_RATIO", 0.34
)
FORMULA_REC_GLOBAL_MAX_CHINESE_CHAR_RATIO = env_float(
    "FORMULA_REC_GLOBAL_MAX_CHINESE_CHAR_RATIO", 0.18
)
FORMULA_REC_GLOBAL_MIN_MATH_BLOCK_RATIO = env_float(
    "FORMULA_REC_GLOBAL_MIN_MATH_BLOCK_RATIO", 0.50
)

# 公式模型输出的防循环、畸形结果阈值。
FORMULA_REC_MAX_OUTPUT_LENGTH = env_int("FORMULA_REC_MAX_OUTPUT_LENGTH", 1800)
FORMULA_REC_MAX_EMPTY_TEXT_COMMANDS = env_int(
    "FORMULA_REC_MAX_EMPTY_TEXT_COMMANDS", 8
)

# 混合正文页面中的局部公式岛：用于 κν=αν/ρ 这类嵌在中文正文下方的公式。
FORMULA_REC_LOCAL_ISLAND_PRIORITY = env_float(
    "FORMULA_REC_LOCAL_ISLAND_PRIORITY", 3.8
)
FORMULA_REC_LOCAL_ISLAND_MAX_FRAGMENT_LEN = env_int(
    "FORMULA_REC_LOCAL_ISLAND_MAX_FRAGMENT_LEN", 12
)
FORMULA_REC_LOCAL_ISLAND_MAX_GAP_X = env_float(
    "FORMULA_REC_LOCAL_ISLAND_MAX_GAP_X", 180.0
)
FORMULA_REC_LOCAL_ISLAND_MAX_GAP_Y = env_float(
    "FORMULA_REC_LOCAL_ISLAND_MAX_GAP_Y", 55.0
)
FORMULA_REC_LOCAL_ISLAND_PAD_X = env_float(
    "FORMULA_REC_LOCAL_ISLAND_PAD_X", 0.45
)
FORMULA_REC_LOCAL_ISLAND_PAD_TOP = env_float(
    "FORMULA_REC_LOCAL_ISLAND_PAD_TOP", 0.30
)
FORMULA_REC_LOCAL_ISLAND_PAD_BOTTOM = env_float(
    "FORMULA_REC_LOCAL_ISLAND_PAD_BOTTOM", 0.80
)

# ========================================================
# bbox / candidate helpers
# ========================================================


def _runtime_bool(value, default=False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return bool(default)


def _runtime_float(value, default=0.0) -> float:
    try:
        return float(value)
    except Exception:
        return float(default)


def apply_runtime_params(params) -> None:
    """Apply GUI formula-recognition settings without re-importing the package."""
    global FORMULA_REC_USE_OCR_CANDIDATES, FORMULA_REC_RETRY_ON_INVALID, FORMULA_REC_CROP_PAD
    params = params or {}
    FORMULA_REC_USE_OCR_CANDIDATES = _runtime_bool(
        params.get("formula_rec_use_ocr_candidates", FORMULA_REC_USE_OCR_CANDIDATES),
        FORMULA_REC_USE_OCR_CANDIDATES,
    )
    FORMULA_REC_RETRY_ON_INVALID = _runtime_bool(
        params.get("formula_rec_retry_on_invalid", FORMULA_REC_RETRY_ON_INVALID),
        FORMULA_REC_RETRY_ON_INVALID,
    )
    FORMULA_REC_CROP_PAD = max(
        0.1,
        _runtime_float(params.get("formula_rec_crop_pad", FORMULA_REC_CROP_PAD), FORMULA_REC_CROP_PAD),
    )
