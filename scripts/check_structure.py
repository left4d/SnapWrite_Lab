from __future__ import annotations

import ast
import builtins
import dis
import importlib
import inspect
from pathlib import Path
import py_compile
import re
import subprocess
import sys
import types

ROOT = Path(__file__).resolve().parents[1]


def python_files():
    return [path for path in ROOT.rglob("*.py") if "__pycache__" not in path.parts]


def compile_python() -> None:
    errors = []
    for path in python_files():
        try:
            py_compile.compile(str(path), doraise=True)
        except Exception as exc:
            errors.append((path, exc))
    if errors:
        for path, exc in errors:
            print(f"COMPILE ERROR {path.relative_to(ROOT)}: {exc}")
        raise SystemExit(1)
    print(f"[ok] compiled {len(python_files())} Python files")


def enforce_module_size(limit: int = 600) -> None:
    oversized = []
    for path in python_files():
        count = len(path.read_text(encoding="utf-8").splitlines())
        if count > limit:
            oversized.append((path.relative_to(ROOT), count))
    if oversized:
        for path, count in oversized:
            print(f"OVERSIZED {path}: {count}")
        raise SystemExit(1)
    print(f"[ok] no Python module exceeds {limit} lines")


def import_smoke_test() -> None:
    modules = [
        "config.defaults",
        "common.schemas",
        "common.text_fixer",
        "common.formula_utils",
        "ocr.model_manager",
        "ocr.paddleEnter",
        "ocr.FormulaRec",
        "ocr.merge_json",
        "handwriting.core",
        "handwriting.layout",
        "handwriting.FormulaRender",
        "app.api",
        "main",
    ]
    sys.path.insert(0, str(ROOT))
    for name in modules:
        importlib.import_module(name)
    print(f"[ok] imported {len(modules)} compatibility modules")



def _walk_code_objects(code):
    yield code
    for constant in code.co_consts:
        if isinstance(constant, types.CodeType):
            yield from _walk_code_objects(constant)


def runtime_global_checks() -> None:
    """Catch split-module bugs that compilation cannot see.

    In particular, ``from module import *`` never imports underscore-prefixed
    helpers. Those failures only appear when a rarely used branch executes.
    """
    sys.path.insert(0, str(ROOT))
    modules = []
    for path in python_files():
        relative = path.relative_to(ROOT)
        if relative.parts[0] in {"tests", "scripts"}:
            continue
        if path.name == "__init__.py":
            module_name = ".".join(relative.parent.parts)
        else:
            module_name = ".".join(relative.with_suffix("").parts)
        if module_name:
            modules.append(module_name)

    missing = []
    for module_name in sorted(set(modules)):
        module = importlib.import_module(module_name)
        functions = []
        for obj in vars(module).values():
            if inspect.isfunction(obj) and getattr(obj, "__module__", None) == module_name:
                functions.append(obj)
            elif inspect.isclass(obj) and getattr(obj, "__module__", None) == module_name:
                for member in vars(obj).values():
                    if isinstance(member, (staticmethod, classmethod)):
                        member = member.__func__
                    if inspect.isfunction(member):
                        functions.append(member)

        for function in functions:
            available = set(function.__globals__) | set(dir(builtins))
            for code in _walk_code_objects(function.__code__):
                for instruction in dis.get_instructions(code):
                    if instruction.opname == "LOAD_GLOBAL" and instruction.argval not in available:
                        missing.append(
                            (module_name, function.__qualname__, code.co_name, instruction.argval)
                        )

    if missing:
        for module_name, function_name, code_name, symbol in missing:
            print(f"MISSING GLOBAL {module_name}:{function_name}/{code_name} -> {symbol}")
        raise SystemExit(1)
    print(f"[ok] runtime global audit passed for {len(set(modules))} modules")


def compatibility_contract_checks() -> None:
    contracts = {
        "ocr.paddleEnter": ["ocr_single_image", "batch_ocr", "postprocess_ocr_blocks"],
        "ocr.FormulaRec": ["Candidate", "CandidateBuilder", "LayoutFormulaPipeline"],
        "ocr.merge_json": ["DocumentContext", "Pipeline", "CollisionNmsStage", "process_directory"],
        "ocr.model_manager": ["ModelManager", "model_manager", "sync_ocr_runtime_params"],
        "handwriting.core": ["HandwriteGenerator", "handwrite_generator"],
        "handwriting.Latex": ["RenderContext", "BaseBlock", "FormulaBlock", "TextBlock", "BlockFactory"],
        "handwriting.FormulaRender": ["WriterProfile", "GlyphRenderer", "StrokeRenderer", "render_latex_to_image"],
        "handwriting.layout": ["LayoutEngine", "generate_image_from_json"],
        "main": ["HandwriteApi", "main"],
    }
    for module_name, symbols in contracts.items():
        module = importlib.import_module(module_name)
        absent = [symbol for symbol in symbols if not hasattr(module, symbol)]
        if absent:
            raise SystemExit(f"Compatibility contract failed for {module_name}: {absent}")
    print(f"[ok] verified {sum(map(len, contracts.values()))} compatibility symbols")


def architecture_checks() -> None:
    violations = []
    for path in (ROOT / "ocr").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
        if any(name == "handwriting.core" or name.startswith("handwriting.core.") for name in imported):
            violations.append(path.relative_to(ROOT))
    if violations:
        print("OCR must not depend on handwriting.core:")
        for path in violations:
            print(f"  {path}")
        raise SystemExit(1)
    print("[ok] OCR configuration is independent from handwriting.core")


def check_javascript() -> None:
    files = sorted(
        path for path in ROOT.rglob("*.js")
        if "node_modules" not in path.parts
    )
    for path in files:
        subprocess.run(["node", "--check", str(path)], check=True, capture_output=True)
    subprocess.run(["node", str(ROOT / "tests/frontend_smoke.js")], check=True)
    print(f"[ok] checked {len(files)} JavaScript files and frontend smoke test")


def report_frontend_assets() -> None:
    web = ROOT / "web"
    refs = set()
    for page_name in ("index.html", "splash.html"):
        page = web / page_name
        if not page.is_file():
            raise SystemExit(f"Missing frontend entry page: {page_name}")
        html = page.read_text(encoding="utf-8")
        refs.update(re.findall(r'<(?:link|script)[^>]+(?:href|src)=["\']([^"\']+)', html))

    css = (web / "style.css").read_text(encoding="utf-8")
    refs.update(re.findall(r'@import\s+url\(["\']?([^"\')]+)', css))
    refs = {ref for ref in refs if not re.match(r"^[a-z]+://", ref, re.I)}
    missing = sorted(ref for ref in refs if not (web / ref).is_file())
    print(f"[ok] frontend assets provided: {len(refs) - len(missing)}/{len(refs)}")
    if missing:
        for ref in missing:
            print(f"MISSING FRONTEND ASSET {ref}")
        raise SystemExit(1)


def main() -> None:
    compile_python()
    enforce_module_size()
    architecture_checks()
    import_smoke_test()
    runtime_global_checks()
    compatibility_contract_checks()
    check_javascript()
    report_frontend_assets()


if __name__ == "__main__":
    main()
