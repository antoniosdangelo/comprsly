"""The spell checker the engine talks to, and where its offsets come from.

Two things are checked here and neither needs a spell checker to exist:

  1. The engine picks the right one for the machine. Windows answers through
     COM, macOS through NSSpellChecker, and a machine with neither still has
     to work, because the 75 entry override table is scanned whatever the
     checker says and that is how "teh" is fixed on a Mac today.

  2. The UTF-16 offset translation, which both checkers need. It lives in
     engine/ so there is one copy rather than two, because the bug it fixes
     once corrupted a user's text and a second copy is how one of two gets
     fixed.
"""

import importlib
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import suggestion_engine
from engine.text_offsets import utf16_index_map

ROCKET = "\U0001f680"


class TheEngineTalksToWhicheverCheckerThisMachineHas(unittest.TestCase):

    def speller_on(self, platform, offer=None, missing=()):
        """Which checker the engine picks, re-imported as another machine.

        Returns the value rather than the module, because reload() hands
        back the SAME module object: read it afterwards and you are reading
        the state this method restored, not the state it measured. That
        caught me out writing this.
        """
        import builtins
        real_import, was_platform = builtins.__import__, sys.platform
        planted = []
        if offer is not None:
            # Planted even when a real module of that name exists, which is
            # the case for winspell here and for macspell once it lands: an
            # already imported module would shadow the stand-in and the test
            # would quietly be measuring the real thing instead.
            planted.append((offer.__name__, sys.modules.get(offer.__name__)))
            sys.modules[offer.__name__] = offer

        def blocked(name, *args, **kwargs):
            if name in missing:
                raise ImportError("not on this machine: %s" % name)
            return real_import(name, *args, **kwargs)

        sys.platform, builtins.__import__ = platform, blocked
        for name in missing:
            sys.modules.pop(name, None)
        try:
            return importlib.reload(suggestion_engine).speller
        finally:
            sys.platform, builtins.__import__ = was_platform, real_import
            for name, before in planted:
                if before is None:
                    del sys.modules[name]
                else:
                    sys.modules[name] = before
            importlib.reload(suggestion_engine)

    def stand_in(self, name):
        fake = types.ModuleType(name)
        fake.is_available = lambda: True
        return fake

    # The four cases are asked with stand-ins on every machine, because the
    # question is which name the engine reaches for, not whether this
    # particular computer can import it. Asking for the real winspell on a
    # Mac gets None (there is no COM there) and asking for the real macspell
    # on Windows gets None too, so a test written that way passes on one
    # machine and fails on the other while the code is perfectly fine. That
    # is what it did, on the Mac runner, 2026-11-29.

    def test_a_mac_gets_the_mac_one(self):
        fake = self.stand_in("macspell")
        self.assertIs(fake, self.speller_on("darwin", offer=fake))

    def test_windows_gets_the_windows_one(self):
        fake = self.stand_in("winspell")
        self.assertIs(fake, self.speller_on("win32", offer=fake))

    def test_a_mac_without_pyobjc_still_loads(self):
        """A bare checkout, or a build that left the module out. The engine
        has to come up: the override table is most of what spelling does,
        and it is how a Mac has been fixing "teh" with no checker at all."""
        self.assertIsNone(self.speller_on("darwin", missing=("macspell",)))

    def test_a_windows_without_comtypes_still_loads(self):
        self.assertIsNone(self.speller_on("win32", missing=("winspell",)))

    def test_linux_has_none_on_purpose(self):
        """Not an oversight and not an accident of the import failing: Linux
        is named in the choice so that it cannot quietly start reaching for
        the Windows checker the day somebody installs comtypes there."""
        fake = self.stand_in("winspell")
        self.assertIsNone(self.speller_on("linux", offer=fake))

    def test_and_this_machine_really_got_the_right_one(self):
        """The stand-ins above prove the choice; this proves the thing
        chosen is really importable here. Skipped where it is not, which is
        a bare checkout with no comtypes and no pyobjc."""
        want = "macspell" if sys.platform == "darwin" else "winspell"
        found = suggestion_engine.speller
        if found is None:
            self.skipTest("no %s on this machine" % want)
        self.assertEqual(want, found.__name__)

    def test_the_engine_is_left_as_it_was_found(self):
        """These tests re-import the engine. If one of them leaves it
        pointing at a fake, every test that runs after it is measuring a
        fake and passing for the wrong reason."""
        expected = "macspell" if sys.platform == "darwin" else "winspell"
        found = suggestion_engine.speller
        self.assertTrue(found is None or found.__name__ == expected, found)

    def test_it_is_chosen_by_platform_not_by_a_lucky_import(self):
        """An import that happens to succeed on the wrong OS fails later, at
        the first call, where it reads as the checker having broken."""
        with open(os.path.join(HERE, "suggestion_engine.py"),
                  encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn('if sys.platform == "darwin":', source)
        self.assertIn("import macspell as speller", source)
        self.assertIn("import winspell as speller", source)

    def test_the_rules_only_ever_ask_the_one_name(self):
        with open(os.path.join(HERE, "suggestion_engine.py"),
                  encoding="utf-8") as handle:
            code = [line for line in handle
                    if "winspell." in line and not line.lstrip().startswith("#")]
        self.assertEqual([], code,
                         "a rule is talking to Windows by name: %s" % code)


class WhereACharacterIsWhenTheSystemCounts(unittest.TestCase):
    """Both checkers report offsets in UTF-16 code units. Python indexes by
    code point. They agree until an emoji, and prompts are full of emoji.

    The measured bug, 2026-07-22: on "hey <rocket> fix teh code" the engine
    sliced out 'eh ' instead of 'teh', asked Windows to fix THAT, and offered
    "edh", which applied would have corrupted what the user wrote.
    """

    def test_plain_text_maps_to_itself(self):
        text = "fix teh code"
        table = utf16_index_map(text)
        self.assertEqual(list(range(len(text) + 1)), table)

    def test_an_emoji_shifts_everything_after_it_by_one(self):
        text = "hey %s fix teh code" % ROCKET
        table = utf16_index_map(text)
        # UTF-16 puts the rocket in two units, so the checker calls "teh"
        # one later than Python does.
        utf16_start = text.index("teh") + 1
        self.assertEqual(text.index("teh"), table[utf16_start])
        self.assertEqual("teh", text[table[utf16_start]:table[utf16_start + 3]])

    def test_the_slice_is_the_word_the_checker_meant(self):
        """The whole point, stated as the thing that went wrong."""
        text = "hey %s fix teh code" % ROCKET
        table = utf16_index_map(text)
        start, length = text.index("teh") + 1, 3      # as UTF-16 counts it
        # Trusting the checker's offsets is what the bug was:
        self.assertEqual("eh ", text[start:start + length])
        # Translating them is the fix:
        self.assertEqual("teh", text[table[start]:table[start + length]])

    def test_there_is_an_end_sentinel_to_land_on(self):
        """A (start + length) that lands one past the last character has to
        be resolvable, or the final word of a text cannot be corrected."""
        for text in ("", "a", "hi %s" % ROCKET):
            table = utf16_index_map(text)
            self.assertEqual(len(text), table[-1])

    def test_it_imports_nothing(self):
        """It lives in engine/, which a Mac build reuses unchanged.
        test_engine_is_portable enforces that for the whole folder; this
        says why this file in particular belongs there."""
        with open(os.path.join(HERE, "engine", "text_offsets.py"),
                  encoding="utf-8") as handle:
            lines = [l for l in handle if l.startswith(("import ", "from "))]
        self.assertEqual([], lines)


if __name__ == "__main__":
    unittest.main()
