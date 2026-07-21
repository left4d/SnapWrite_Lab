"""Lifecycle wrapper for the local Node/MathJax rendering service."""
from __future__ import annotations

import os
import shutil
from pathlib import Path
import socket
import subprocess
import sys
import time
from typing import Optional


class MathJaxService:
    def __init__(self, script: Path, host: str = "127.0.0.1", port: int = 3000):
        self.script = script
        self.host = host
        self.port = port
        self.process: Optional[subprocess.Popen] = None

    def _node_executable(self) -> str:
        bundled = self.script.parent / "runtime" / "node" / "node.exe"
        if bundled.is_file():
            return str(bundled)
        system_node = shutil.which("node")
        if system_node:
            return system_node
        raise FileNotFoundError(
            "未找到 Node.js：请将 node.exe 放到 runtime/node/node.exe，"
            "或在系统 PATH 中安装 Node.js。"
        )

    def _healthy(self) -> bool:
        try:
            with socket.create_connection((self.host, self.port), timeout=0.15):
                return True
        except OSError:
            return False

    def start(self) -> bool:
        if os.getenv("MATHJAX_AUTOSTART", "1").strip().lower() in {"0", "false", "off"}:
            return False
        if self._healthy():
            return False
        if not self.script.is_file():
            raise FileNotFoundError(f"MathJax 服务脚本不存在: {self.script}")

        creationflags = 0x08000000 if sys.platform == "win32" else 0
        self.process = subprocess.Popen(
            [self._node_executable(), str(self.script)],
            cwd=str(self.script.parent),
            creationflags=creationflags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(30):
            if self._healthy():
                return True
            if self.process.poll() is not None:
                raise RuntimeError(f"MathJax 服务提前退出，退出码: {self.process.returncode}")
            time.sleep(0.1)
        raise RuntimeError("MathJax 服务启动后未通过健康检查")

    def stop(self) -> None:
        if not self.process or self.process.poll() is not None:
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=2)
