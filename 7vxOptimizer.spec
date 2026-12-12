# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for 7vxOptimizer (single-file EXE).
#   python -m PyInstaller --noconfirm --clean 7vxOptimizer.spec

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('assets/app.ico', 'assets'), ('assets/check.png', 'assets'),
           ('assets/fonts', 'assets/fonts'),
           ('assets/social', 'assets/social')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter', 'unittest', 'pydoc', 'test',
        'pkg_resources', 'setuptools', 'pip', 'cryptography',
    ],
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='7vxOptimizer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX-packed EXEs trigger antivirus false positives
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='assets/app.ico',
    uac_admin=False,
)
