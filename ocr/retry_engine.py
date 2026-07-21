from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Tuple

from common.common_utils import safe_predict_batch


from common.validation import ValidationResult
@dataclass
class AttemptResult:
    """单次尝试结果封装，用于多轮重试后的兜底决策"""
    index: int
    validation: ValidationResult
    meta: Dict[str, Any]
    raw: Any = None

    def rank_tuple(self) -> Tuple[int, float, float, int]:
        """
        🌟 核心兜底策略：完美替代老版本的 if-else 逻辑
        优先级排序：
        1. 合法性 (valid: 1 or 0) -> 合法绝对优先
        2. LaTeX 质量分 (quality) -> 结构更完整的优先
        3. 模型置信度 (score) -> 分数高的优先
        4. 文本长度 -> 防止长公式在重试后退化成单一字符的乱码
        """
        text = (self.validation.final_text or "").strip()
        return (
            1 if self.validation.valid else 0,
            float(self.validation.quality),
            float(self.validation.score),
            len(text),
        )


class RetryEngine:
    """
    融合版重试引擎。
    既拥有新版的 AttemptResult 排名兜底架构，又找回了老版的积极重试策略。
    """

    @staticmethod
    def _to_output(best: AttemptResult) -> Dict[str, Any]:
        """统一输出格式"""
        val = best.validation
        meta = best.meta or {}
        return {
            "text": val.final_text,
            "rec_formula": val.final_text,
            "score": float(val.score),
            "quality": float(val.quality),
            "valid": bool(val.valid),
            "reason": val.reason,
            "padded_bbox": meta.get("padded"),
            "original_bbox": meta.get("orig"),
            "pad_factor": meta.get("pad_factor", 1.0),
        }

    @staticmethod
    def run_batch(
            initial_crops: List[Any],
            initial_meta: List[Any],
            predict_batch: Callable[[List[Any]], List[Any]],
            validate: Callable[[Any], ValidationResult],
            regenerate: Callable[[List[int], float], tuple],
            initial_pad: float = 1.0,
            retry_pads: List[float] = None,
            min_accept_quality: float = 0.0,
    ) -> List[dict]:
        """批量重试流水线"""
        n = len(initial_crops)
        if n == 0:
            return []

        # 🌟 核心改动：如果外部没传，默认激活一次 2.0 倍的 Padding 重试 (对齐老版本)
        if retry_pads is None:
            retry_pads = [2.0]

        attempts_by_index: List[List[AttemptResult]] = [[] for _ in range(n)]

        # 第一阶段：初次预测
        results = safe_predict_batch(initial_crops, predict_batch, label="公式批量预测")

        for i, res in enumerate(results):
            meta = dict(initial_meta[i]) if i < len(initial_meta) else {}
            meta["pad_factor"] = initial_pad
            attempts_by_index[i].append(AttemptResult(i, validate(res), meta, res))

        # 第二阶段：失败样本定向重试
        for pad in retry_pads:
            # 筛选出最新一次尝试仍需重试（通常是 valid == False）的索引
            pending = [
                i for i, attempts in enumerate(attempts_by_index)
                if attempts and attempts[-1].validation.retry
            ]
            if not pending:
                break  # 全部合法，提前结束重试

            # 重新裁剪图像
            crops, metas = regenerate(pending, pad)
            retry_results = safe_predict_batch(crops, predict_batch, label="公式重试批量预测")

            # 记录重试结果
            for local_i, res in enumerate(retry_results):
                if local_i >= len(pending):
                    break
                idx = pending[local_i]
                meta = dict(metas[local_i]) if local_i < len(metas) else {}
                meta["pad_factor"] = pad
                attempts_by_index[idx].append(AttemptResult(idx, validate(res), meta, res))

        # 第三阶段：决胜 (从所有尝试中选出最好的一次)
        final_results: List[Dict[str, Any]] = []
        for idx, attempts in enumerate(attempts_by_index):
            if not attempts:
                empty = ValidationResult(False, 0.0, "", False, "no_attempt")
                attempts = [AttemptResult(idx, empty, initial_meta[idx] if idx < len(initial_meta) else {})]

            # 自动利用 rank_tuple 选出本次和历史中最优的那个结果
            best = max(attempts, key=lambda a: a.rank_tuple())
            final_results.append(RetryEngine._to_output(best))

        return final_results
