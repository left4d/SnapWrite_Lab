"""High-level handwritten document generation service."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from .template_factory import build_template_params, create_handright_template

ProgressCallback = Callable[[str], None]


class HandwriteGenerator:
    """Own mutable render settings and orchestrate single/batch generation."""

    def __init__(self, template_params: Optional[Mapping[str, Any]] = None):
        self.template_params: Dict[str, Any] = build_template_params(dict(template_params or {}))
        self.template = None

    def modify_template_params(self, **kwargs) -> None:
        self.template_params.update(kwargs)
        # The advanced renderer does not need handright.Template.  Construct the
        # fallback template only when a font and handright are actually available.
        try:
            self.generate_template()
        except (FileNotFoundError, RuntimeError):
            self.template = None

    def generate_template(self):
        self.template = create_handright_template(self.template_params)
        return self.template

    @staticmethod
    def _write_single_text_json(text: str, path: Path) -> None:
        blocks = []
        paragraphs = text.split("\n")
        for index, paragraph in enumerate(paragraphs):
            content = paragraph + ("\n" if index < len(paragraphs) - 1 else "")
            if content:
                blocks.append(
                    {
                        "id": f"single_txt_{index}",
                        "content_type": "text",
                        "layout_type": "paragraph",
                        "content": content,
                        "layout_info": {"is_new_paragraph": True},
                    }
                )
        path.write_text(json.dumps({"blocks": blocks}, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def _numeric_pngs(output_path: Path) -> Dict[int, str]:
        files = sorted(
            (item for item in output_path.glob("*.png") if item.stem.isdigit()),
            key=lambda item: int(item.stem),
        )
        return {index: str(item) for index, item in enumerate(files)}

    @staticmethod
    def _clear_numeric_pngs(output_path: Path) -> None:
        for item in output_path.glob("*.png"):
            if item.stem.isdigit():
                try:
                    item.unlink()
                except OSError:
                    pass

    def generate_image(self, text: str, output_dir: Optional[str] = None) -> Dict[int, str]:
        output_path = Path(output_dir or self.template_params.get("default_img_output_path", "outputs"))
        output_path.mkdir(parents=True, exist_ok=True)
        self._clear_numeric_pngs(output_path)

        temp_json = output_path / "single_preview.json"
        self._write_single_text_json(text, temp_json)

        try:
            from handwriting.layout import generate_image_from_json

            ok = generate_image_from_json(str(temp_json), str(output_path), self.template_params)
            if not ok:
                raise RuntimeError("高级排版引擎未生成页面")
        except Exception as advanced_error:
            if self.template is None:
                self.generate_template()
            try:
                from handright import handwrite

                for index, image in enumerate(handwrite(text, self.template), start=1):
                    image.save(output_path / f"{index}.png")
            except Exception as fallback_error:
                raise RuntimeError(
                    f"高级渲染失败: {advanced_error}; 基础回退也失败: {fallback_error}"
                ) from fallback_error

        return self._numeric_pngs(output_path)

    def generate_from_folder(
        self,
        folder_path: str,
        params: Mapping[str, Any],
        progress_callback: ProgressCallback = print,
        output_root: str = "outputs",
    ) -> None:
        source_dir = Path(folder_path)
        json_files = sorted(
            source_dir.glob("*_sum.json"),
            key=lambda path: int(path.name.split("_", 1)[0])
            if path.name.split("_", 1)[0].isdigit()
            else float("inf"),
        )
        if not json_files:
            progress_callback("未在目标文件夹中找到 _sum.json 文件，跳过生成。")
            return

        self.modify_template_params(**dict(params))
        progress_callback("正在加载排版引擎与渲染参数...")
        from handwriting.layout import generate_image_from_json

        total = len(json_files)
        for index, json_file in enumerate(json_files, start=1):
            progress_callback(f"正在进行智能图文混排与渲染: {json_file.name} ({index}/{total})")
            target_dir = Path(output_root) / json_file.name.replace("_sum.json", "")
            target_dir.mkdir(parents=True, exist_ok=True)
            self._clear_numeric_pngs(target_dir)
            generate_image_from_json(str(json_file), str(target_dir), self.template_params)


# Historical public name retained for existing imports and plugins.
handwrite_generator = HandwriteGenerator
