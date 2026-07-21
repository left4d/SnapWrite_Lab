from __future__ import annotations

import io
import sys
from pathlib import Path

from common.stdio import configure_safe_stdio
from ocr.merge.context import DocumentContext, Pipeline
from ocr.merge.stages import FinalizeOutputStage


def test_safe_stdio_reconfigures_gbk_stream(monkeypatch):
    raw = io.BytesIO()
    gbk_stream = io.TextIOWrapper(raw, encoding="gbk")
    monkeypatch.setattr(sys, "stdout", gbk_stream)
    configure_safe_stdio()
    print("✅ Unicode 日志不会导致任务失败")
    sys.stdout.flush()
    assert "Unicode" in raw.getvalue().decode("utf-8")


def test_merge_finalize_uses_callback_not_console(tmp_path: Path):
    messages = []
    context = DocumentContext(
        work_dir=str(tmp_path),
        prefix="1",
        merged_blocks=[],
        log=messages.append,
    )
    result = Pipeline([FinalizeOutputStage()]).run(context)
    assert result is context
    assert messages and messages[0].startswith("成功生成融合文件")
    assert (tmp_path / "1_sum.json").is_file()
