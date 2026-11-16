# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_all

# Playwright's Python package carries a ~110 MB Node driver, and it is useless
# without a Chromium build (`playwright install chromium`), which is not bundled.
# Set BIJ_BUNDLE_PLAYWRIGHT=1 to ship JS rendering; the default keeps the
# installer at its previous size and the crawler warns loudly if a user turns
# JS rendering on without it.
BUNDLE_PLAYWRIGHT = os.environ.get("BIJ_BUNDLE_PLAYWRIGHT", "0") == "1"

datas = [('icons', 'icons'), ('theme_bw.json', '.')]
binaries = []
hiddenimports = ['customtkinter', 'PIL._tkinter_finder', 'duckdb', 'curl_cffi', 'uuid', 'openpyxl']
if BUNDLE_PLAYWRIGHT:
    hiddenimports += ['playwright', 'playwright.sync_api']
tmp_ret = collect_all('customtkinter')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('curl_cffi')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
if BUNDLE_PLAYWRIGHT:
    tmp_ret = collect_all('playwright')
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('duckdb')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Even with hiddenimports removed, PyInstaller follows `from playwright...`
    # inside crawler.py and drags the 102 MB Node driver in. Exclude it outright
    # unless the build explicitly opts in.
    excludes=[] if BUNDLE_PLAYWRIGHT else ['playwright'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Boost It Junior',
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
    icon=['icons/icon.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Boost It Junior',
)
