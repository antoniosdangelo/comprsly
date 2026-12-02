# -*- mode: python ; coding: utf-8 -*-
import os
import uiautomation
from PyInstaller.utils.hooks import collect_all

# Resolved from wherever uiautomation is actually installed rather than
# hardcoded, the old hardcoded path only existed on one machine and broke
# every other environment (e.g. CI) outright.
_uia_bin_dir = os.path.join(os.path.dirname(uiautomation.__file__), 'bin')

# The new web-based Settings UI (2026-07-22) renders in WebView2 via pywebview,
# which drives the WebView2 SDK through pythonnet (clr). Bundling these into
# the frozen exe needs ALL of each package's data files + native DLLs + the
# platform backend module, so collect_all is the reliable way rather than
# hand-listing. If the web UI ever fails to load in the frozen build, the app
# falls back to the legacy Tk settings, so this can't brick the exe.
_wv_d, _wv_b, _wv_h = collect_all('webview')
_pn_d, _pn_b, _pn_h = collect_all('pythonnet')
_cl_d, _cl_b, _cl_h = collect_all('clr_loader')

a = Analysis(
    ['../backend/main.py'],
    pathex=['../backend'],
    # engine/ is imported by main.py; name it so the frozen build keeps it.

    binaries=[(os.path.join(_uia_bin_dir, 'UIAutomationClient_VC140_X64.dll'), 'uiautomation/bin'), (os.path.join(_uia_bin_dir, 'UIAutomationClient_VC140_X86.dll'), 'uiautomation/bin')] + _wv_b + _pn_b + _cl_b,
    datas=[('../frontend/assets', 'assets'), ('../frontend/webui', 'webui')] + _wv_d + _pn_d + _cl_d,
    # winspell drives the Windows spell-check COM API through comtypes.
    # Naming these explicitly stops PyInstaller silently omitting parts of
    # comtypes, which is what disabled spelling in the packaged build.
    hiddenimports=['engine', 'engine.geometry', 'engine.storage', 'comtypes', 'comtypes.automation', 'comtypes._post_coinit', 'winspell',
                   'webui', 'clr', 'webview', 'webview.platforms.edgechromium'] + _wv_h + _pn_h + _cl_h,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# A folder build (onedir), not a single exe, since 2026-12-01.
#
# A single exe unpacks everything into %TEMP%\_MEIxxxxxx every time it starts
# and runs from there. Comprsly runs for days, and on Antonio's machine a Temp
# cleanup deleted part of that folder while it was running: the next window it
# opened failed with "Tcl data directory ...\_MEI320282\_tcl_data not found".
# Any disk or temp cleaner can do that to a long running single exe app.
#
# As a folder, nothing is unpacked at run time. The installer copies the whole
# folder into %LOCALAPPDATA%\Comprsly once and it runs from there, so there is
# nothing in Temp to delete. It also stops the AI inference worker, which is
# this same exe started a second time, from unpacking another 50 MB copy into
# Temp each time it starts.
#
# runtime_tmpdir was the other option and was turned down: it is fixed at
# build time, so a per user path cannot be baked in, and PyInstaller does not
# document expanding %LOCALAPPDATA% in it on Windows.
#
# Both path helpers in main.py keep working as they are: resource_path reads
# sys._MEIPASS, which PyInstaller points at the _internal folder here, and
# install_dir_path reads the exe's own folder, which is still the install
# folder.
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Comprsly',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # upx=False deliberately (2026-07-22 market audit): UPX-packed exes are
    # a classic antivirus/SmartScreen heuristic trigger, and this binary is
    # already unsigned + PyInstaller-built. A few MB of size is not worth
    # extra AV false positives on an app whose #1 distribution blocker is
    # already SmartScreen reputation.
    upx=False,
    upx_exclude=[],
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['../frontend/assets/icon.ico'],
    # Names the app to Windows itself (Task Manager, taskbar tooltip, file
    # properties). The exe file name alone is what the OS falls back to
    # without this, which is why it still said TokenSaver everywhere.
    version='version_info.txt',
)

# The folder itself: dist\Comprsly\Comprsly.exe beside dist\Comprsly\_internal\,
# which holds Python, the DLLs and the data, the Tcl folder among them.
# upx=False for the reason given on the exe above.
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Comprsly',
)
