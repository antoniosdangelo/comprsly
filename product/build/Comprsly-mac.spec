# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the macOS build.

Separate from Comprsly.spec rather than branching inside it: the two have
different entry points, different hidden imports and different bundle rules,
and a spec full of `if sys.platform` is how one platform's build quietly
breaks the other. Windows has a Store submission pending, so its spec is left
alone entirely.

Produces Comprsly.app. Unsigned until the Apple Developer account exists, so
Gatekeeper will refuse to open it on a download: the user has to right click,
Open, and confirm once. That is an install instruction, not a bug.
"""

import glob
import os

from PyInstaller.utils.hooks import collect_all

block_cipher = None

# The AI step: onnxruntime_genai, plus onnxruntime's own libonnxruntime dylib,
# which genai finds by looking in onnxruntime/capi. Same as the Linux spec.
_ai_d, _ai_b, _ai_h = collect_all('onnxruntime_genai')
import onnxruntime as _ort  # noqa: E402

_ai_d += [(f, 'onnxruntime/capi') for f in glob.glob(os.path.join(
    os.path.dirname(_ort.__file__), 'capi', 'libonnxruntime*.dylib'))]
assert any('libonnxruntime' in f for f, _ in _ai_d), 'libonnxruntime dylib not found'

# icon.icns is generated from icon.png by the macOS workflow, using iconutil,
# which exists only on macOS. Build without an icon rather than fail when it is
# absent, so the spec still works for a local test build.
_ICON = '../frontend/assets/icon.icns'
if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(SPEC)), _ICON)):
    _ICON = None

a = Analysis(
    ['../backend/main_mac.py'],
    pathex=['../backend'],
    binaries=_ai_b,
    datas=[('../frontend/assets', 'assets'), ('../frontend/webui', 'webui')] + _ai_d,
    hiddenimports=_ai_h + [
        'engine', 'engine.geometry', 'engine.storage', 'engine.llm_titles', 'prompt_trim', 'phrase_library',
        'platform_mac', 'platform_mac.accessibility', 'platform_mac.input',
        'platform_mac.processes', 'platform_mac.autostart', 'platform_mac.paths',
        'AppKit', 'Quartz', 'ApplicationServices', 'objc',
        # The badge: shared artwork, drawn with PIL, shown through Tk.
        'badge_art', 'suggestion_engine',
        # Which language a text box is written in, see language.py.
        'language',
        # The Mac's own spell checker. Imported by name from the engine, so
        # static analysis does not see it.
        'macspell',
        # The review card: the shared class, and the macOS answers it asks
        # for. Both are reached through a function level import in
        # main_mac.py, which PyInstaller does follow, but naming them is
        # cheaper than finding out in a built bundle that it did not.
        'review_card', 'mac_card', 'mac_badge',
        # Step two: the shared steps, the model runner and its engine.
        'card_steps', 'local_model', 'onnxruntime_genai', 'onnxruntime',
        'PIL', 'PIL.Image', 'PIL.ImageDraw', 'PIL.ImageTk',
        'tkinter',
    ],
    hookspath=[],
    runtime_hooks=[],
    # Windows only, and importing them here would fail the build outright.
    excludes=['uiautomation', 'comtypes', 'pythonnet', 'clr', 'winspell', 'win32api'],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='Comprsly',
    debug=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=False, name='Comprsly',
)

app = BUNDLE(
    coll,
    name='Comprsly.app',
    icon=_ICON,
    bundle_identifier='com.comprsly.app',
    info_plist={
        'CFBundleName': 'Comprsly',
        'CFBundleDisplayName': 'Comprsly',
        'CFBundleShortVersionString': '1.1.6',
        'CFBundleVersion': '1.1.6',
        'NSHighResolutionCapable': True,
        # No Dock icon: Comprsly lives in the menu bar and floats a badge. A
        # Dock icon would imply a window it does not have.
        'LSUIElement': True,
        'LSMinimumSystemVersion': '12.0',
        # Shown in the permission dialog, so it has to say something true and
        # specific. macOS gives the user this sentence and nothing else.
        'NSAppleEventsUsageDescription':
            'Comprsly reads the text box you are typing in so it can suggest a '
            'shorter prompt. Nothing you type leaves your Mac.',
    },
)
