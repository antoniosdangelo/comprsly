"""Where a character is, counted the way the operating system counts.

Both spell checkers this product uses hand back offsets in UTF-16 code
units, because that is what an NSString and a COM BSTR are made of. Python
strings are indexed by code point. The two agree until someone types an
emoji, and prompts are full of emoji.
"""


def utf16_index_map(text):
    """Maps UTF-16 code-unit offsets -> Python code-point offsets.

    Real data-corruption bug found 2026-07-22 (market audit): the COM spell
    checker receives the text as UTF-16 and reports StartIndex/Length in
    UTF-16 CODE UNITS, but Python strings index by CODE POINTS. Any astral
    character (an emoji is the everyday case: one Python code point, TWO
    UTF-16 units) shifts every COM offset after it by one. Measured on
    "hey 🚀 fix teh code": the engine sliced out 'eh ' instead of
    'teh', asked Windows to fix THAT, and offered garbage ("edh") whose
    application would corrupt the user's text. Emoji are routine in chat
    prompts, so the offsets must be translated, not trusted.

    It lives here rather than in winspell.py because macOS reports the same
    offsets in the same units and would otherwise need the same fix written
    a second time, which is how one of two copies gets fixed.

    Table has one entry per UTF-16 unit plus a final end sentinel, so a
    (start + length) one-past-the-end index is always resolvable.
    """
    table = []
    for i, ch in enumerate(text):
        table.append(i)
        if ord(ch) > 0xFFFF:  # astral char: a surrogate PAIR in UTF-16
            table.append(i)
    table.append(len(text))
    return table
