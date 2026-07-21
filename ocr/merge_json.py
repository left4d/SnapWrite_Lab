"""Backward-compatible merge pipeline entry point."""
from __future__ import annotations
import glob
import os
from .merge.context import DocumentContext, BaseStage, Pipeline, DataLoaderStage, GeometryDedupStage, SemanticRegexStage
from .merge.collision import CollisionNmsStage
from .merge.stages import DualTrackFlowStage, FinalizeOutputStage

def process_directory(work_dir: str, log=None):
    pipeline = Pipeline([
        DataLoaderStage(),
        GeometryDedupStage(),
        SemanticRegexStage(),
        CollisionNmsStage(),
        DualTrackFlowStage(),
        FinalizeOutputStage(),
    ])

    layout_files = glob.glob(os.path.join(work_dir, "*_layout.json"))
    for layout_path in layout_files:
        base_name = os.path.basename(layout_path)
        prefix = base_name.split("_")[0]
        context = DocumentContext(work_dir=work_dir, prefix=prefix, log=log)
        pipeline.run(context)


if __name__ == "__main__":
    TARGET_DIR = "ocr_temp"
    if os.path.exists(TARGET_DIR):
        process_directory(TARGET_DIR)
