"""PyInstaller runtime hook for Unicode-safe streams and hidden child windows."""
from common.stdio import configure_safe_stdio
from common.windows_subprocess import configure_hidden_subprocesses

configure_safe_stdio()
configure_hidden_subprocesses()
