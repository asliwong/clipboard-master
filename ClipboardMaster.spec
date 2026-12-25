# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

datas = [('donate_qr.png', '.')]
datas += collect_data_files('jieba')


a = Analysis(
    ['app.py'],
    pathex=['.'],
    binaries=[],
    datas=datas,
    # winrt 是 ocr.py 里 __import__ 动态导入的，PyInstaller 静态分析看不见，必须写死；
    # winrt-runtime 自带的 hook 会把各分包的 _table.pywinrt 数据文件一并收进去
    hiddenimports=['pystray._win32', 'qrcode', 'qrcode.image.pil',
                   'winrt.windows.media.ocr',
                   'winrt.windows.graphics.imaging',
                   'winrt.windows.storage.streams',
                   'winrt.windows.globalization',
                   'winrt.windows.foundation',
                   'winrt.windows.foundation.collections'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='ClipboardMaster',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icon.ico'],
)
