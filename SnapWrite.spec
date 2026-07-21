# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

# Run this spec from the project root:
#   python -m PyInstaller --noconfirm --clean SnapWrite.spec

datas = [
    ('models', 'models'),
    ('render_server.js', '.'),
    ('node_modules', 'node_modules'),
    ('ttf_library', 'ttf_library'),
    ('web', 'web'),
]
binaries = []
hiddenimports = []

modules_to_collect = [
    'paddle', 'paddleocr', 'paddlex', 'webview', 'cv2', 'shapely', 'pyclipper'
]

for mod in modules_to_collect:
    mod_datas, mod_binaries, mod_hiddenimports = collect_all(mod)
    datas += mod_datas
    binaries += mod_binaries
    hiddenimports += mod_hiddenimports

excludes = [
    'torch', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6', 'tkinter', 'wx',
    'matplotlib', 'bokeh', 'plotly', 'seaborn',
    'numba', 'llvmlite', 'tensorboard',
    'IPython', 'jedi','jieba', 'notebook', 'jupyter', 'pytest',
    'torchaudio', 'torchvision', 'librosa', 'soundfile',
]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=['runtime_hooks/pyi_rth_utf8.py'],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SnapWrite',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='SnapWrite',
)
