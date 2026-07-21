"""HTTP client for the resident MathJax SVG service."""
from __future__ import annotations

from functools import lru_cache
import os
from threading import RLock

import requests

_SESSION = requests.Session()
_SESSION_LOCK = RLock()


def mathjax_url() -> str:
    explicit = os.getenv("MATHJAX_URL")
    if explicit:
        return explicit.rstrip("/")
    host = os.getenv("MATHJAX_HOST", "127.0.0.1")
    port = os.getenv("MATHJAX_PORT", "3000")
    return f"http://{host}:{port}"


@lru_cache(maxsize=512)
def fetch_mathjax_svg(latex: str) -> str:
    expression = str(latex or "")
    if not expression.strip():
        raise ValueError("LaTeX 公式不能为空")
    with _SESSION_LOCK:
        response = _SESSION.post(
            mathjax_url(),
            data=expression.encode("utf-8"),
            timeout=float(os.getenv("MATHJAX_TIMEOUT", "5")),
        )
    if response.status_code != 200:
        detail = response.text.strip()[:500]
        raise RuntimeError(f"MathJax 渲染失败 ({response.status_code}): {detail}")
    return response.text


def clear_mathjax_cache() -> None:
    fetch_mathjax_svg.cache_clear()
