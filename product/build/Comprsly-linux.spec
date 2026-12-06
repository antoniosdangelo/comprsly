# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Linux build, which becomes an AppImage.

Separate from the Windows and macOS specs rather than branching inside one,
for the reason the macOS spec gives: different entry point, different hidden
imports, different packaging rules, and a spec full of `if sys.platform` is
how one platform's build quietly breaks another.

The hard part, stated plainly
------------------------------
Comprsly reads the focused text box through AT-SPI, and the only sane way to
reach AT-SPI from Python is PyGObject, which on every distribution is a
SYSTEM package compiled against the system Python. It does not pip install
cleanly and it does not relocate neatly.

So this build must run under the system python3, with PyInstaller installed
into a virtualenv created with --system-site-packages so that it can see
python3-gi. Building under actions/setup-python instead gives a bundle whose
`import gi` fails at the first keystroke, in front of a user, and never in
CI. The workflow does it the right way and says so.

PyInstaller's gi hooks collect the shared libraries and the .typelib
files. The CI build runs the finished AppImage's own --check afterwards,
which is the only honest test that they travelled.
"""

import os

from PyInstaller.utils.hooks import collect_all

# The AI engine is a compiled library PyInstaller cannot see through, and it
# loads onnxruntime's own libonnxruntime.so from that package's capi folder
# at import time, so both have to travel.
_ai_d, _ai_b, _ai_h = collect_all('onnxruntime_genai')
# It finds that library by globbing onnxruntime/capi/libonnxruntime.so*, so
# it goes in as a plain file at exactly that path; as a binary PyInstaller
# would be free to move it next to the executable.
import glob
import onnxruntime as _ort
_ai_d += [(f, 'onnxruntime/capi') for f in glob.glob(os.path.join(
    os.path.dirname(_ort.__file__), 'capi', 'libonnxruntime.so*'))]
assert any('libonnxruntime' in f for f, _ in _ai_d), 'libonnxruntime.so not found'

block_cipher = None

HERE = os.path.dirname(os.path.abspath(SPEC))
_ICON = os.path.join(HERE, '../frontend/assets/icon.png')
if not os.path.exists(_ICON):
    _ICON = None

a = Analysis(
    ['../backend/main_linux.py'],
    pathex=['../backend'],
    binaries=_ai_b,
    datas=[('../frontend/assets', 'assets'), ('../frontend/webui', 'webui')] + _ai_d,
    hiddenimports=[
        'engine', 'engine.geometry', 'engine.storage', 'engine.llm_titles', 'engine.text_offsets',
        'platform_linux', 'platform_linux.accessibility',
        'platform_linux.window', 'platform_linux.paths',
        # The AI CLI check under a terminal is plain `ps`, shared with the Mac.
        'platform_mac', 'platform_mac.processes',
        # AT-SPI, reached through GObject introspection. gi.repository.Atspi
        # is resolved at run time by name, so nothing static sees it.
        'gi', 'gi.repository.Atspi', 'gi.repository.GLib',
        'gi.repository.GObject',
        # The badge and the card: shared artwork and the shared card, plus
        # the Linux answers each of them asks for.
        'badge_art', 'suggestion_engine', 'language',
        'review_card', 'linux_card', 'linux_badge',
        'PIL', 'PIL.Image', 'PIL.ImageDraw', 'PIL.ImageTk',
        # ImageTk finds Tk through this at run time, so nothing static sees it.
        'PIL._tkinter_finder',
        'tkinter',
        # The local AI step: the model download and the inference worker.
        'card_steps', 'local_model', 'onnxruntime_genai', 'onnxruntime',
    ] + _ai_h,
    hookspath=[],
    runtime_hooks=[],
    # Windows and macOS only. Importing either here would fail the build.
    excludes=['uiautomation', 'comtypes', 'pythonnet', 'clr', 'winspell',
              'win32api', 'AppKit', 'Quartz', 'objc', 'macspell'],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    # Unbuffered output, like python -u: the smoke test reads the app's lines
    # while it is still running, and a pipe otherwise holds them until exit.
    pyz, a.scripts, [('u', None, 'OPTION')],
    exclude_binaries=True,
    name='Comprsly',
    debug=False,
    strip=False,
    upx=False,
    # A console, deliberately. --check prints what works and what does not,
    # and an AppImage a user runs from a terminal to diagnose a problem is
    # useless if its output goes nowhere.
    console=True,
    icon=_ICON,
)

coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=False, name='Comprsly',
)
