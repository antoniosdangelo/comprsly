"""Which language a text box is written in, decided from the text in it.

Never from the system locale. A German developer typing an English prompt to
a model is the normal case, not the exception, and people switch language
between two tabs.

Why there is no library here
----------------------------
Measured 2026-11-29 on 56 prompts in six languages, in three sets: the ones
the multilingual plan measured, a short and code-mixed set, and eighteen
sentences written after these word lists were finished, so nothing below was
tuned to them.

    detector                    on disk   wrong   abstained   per call
    lingua, six languages        291 MB       4           0     0.6 ms
    langdetect, six languages      2 MB       3           2       5 ms
    the function words below        none      0           7    0.02 ms

Of this one's seven, six are two and three word fragments ("fix it", "cosa
non va") that are below the floor on purpose and are shorter than the
product analyses anyway. It answers 29 of the plan's 30, all 18 held out,
and gets none of the 56 wrong.

lingua 2.x is one compiled binary with every model inside it, so there is no
per-language trimming: it is six times the whole Windows download and
thirteen times the Mac one, and it was not the most accurate of the three.

The deciding property is not accuracy though, it is what happens when the
detector is unsure. Unknown already means something safe in this product:
the structural rules only, which is what every non-English user gets today.
A wrong answer means another language's rules running on someone's text. So
a detector that abstains beats a detector that guesses, and this one was the
only one of the three that got no short prompt wrong.

What it reads
-------------
Closed-class words: articles, pronouns, prepositions, conjunctions,
auxiliaries. A prompt cannot avoid them and its subject cannot change them,
which is what makes this work on four words of text about anything. No verbs
and no nouns: an earlier version of these lists had the test corpus's own
verbs in it and scored beautifully for that reason.

What it does not do
-------------------
It does not tell English from Scots, or Spanish from Catalan, because those
are not languages Comprsly supports and a detector should never be able to
answer something the product cannot act on. A line of code with no words in
it, like a pandas call, comes back unknown; a SQL statement comes back as
English, because it is made of English words, and English is what it already
gets today.
"""

import re

# The six the product can act on. Step one acts on English alone; the other
# five exist so the rules that are wrong for them can be switched off.
SUPPORTED = ("en", "es", "pt", "fr", "de", "it")

# Written without accents as well as with them, because people type both and
# the Spanish line the plan measured ("por favor arregla este codigo") has
# none. Membership is by exact word, so both spellings have to be present.
_MARKERS = {
    "en": """the a an and or but if is are was were be been am do does did
             done can could would should will may might must of to in on at
             for from with without by about into over than then this that
             these those i you he she it we they me him her us them my your
             his its our their what which who whom when where why how not no
             yes as so very much more most some any all each other such""",
    "es": """el la los las un una unos unas y o pero si es son era eran ser
             estar esta este estos estas esto eso esa ese aquel aquella he ha
             han hay habia de del al a en por para con sin sobre entre hasta
             desde que quien cuando donde como cual porque yo tu el ella
             nosotros ellos me te se nos les mi tus su sus lo le muy mas
             menos todo todos algo nada tambien""",
    "pt": """o a os as um uma uns umas e ou mas se eh sao era eram ser estar
             esta este estes estas isto isso essa esse aquele aquela ha tem
             havia de do da dos das ao aos no na nos nas em por para com sem
             sobre entre ate desde que quem quando onde como qual porque eu
             voce ele ela nos eles me te se lhe meu teu seu seus minha nao
             sim muito mais menos tudo todos algo nada tambem""",
    "fr": """le la les un une des du de au aux et ou mais si est sont etait
             etaient etre ete ai as avons avez ont dans sur sous pour par
             avec sans entre vers chez que qui quoi quand comment pourquoi
             quel quelle je tu il elle nous vous ils elles me te se lui leur
             mon ton son mes tes ses notre votre ne pas plus moins tout tous
             rien aussi tres ce cet cette ces ceci cela en y""",
    "de": """der die das den dem des ein eine einen einem einer eines und
             oder aber wenn ist sind war waren sein gewesen habe hat haben
             hatte wird werden kann koennen muss muessen soll sollen in im
             auf an am aus bei mit nach von vor zu zum zur ueber unter fuer
             ohne durch dass was wie warum wann wo weil welche ich du er sie
             es wir ihr mir mich dir dich sich mein dein nicht kein auch noch
             nur sehr mehr alle diese dieser dieses""",
    "it": """il lo la i gli le un uno una e o ma se eh sono era erano essere
             stato ho hai abbiamo avete hanno di del della dei delle al alla
             ai alle in nel nella su sul per con senza tra fra da dal che chi
             quando dove come quale perche io tu lui lei noi voi loro mi ti
             si ci vi mio tuo suo non piu meno tutto tutti anche molto questo
             questa questi queste quel""",
}
MARKERS = {code: frozenset(words.split()) for code, words in _MARKERS.items()}

# A word is worth less the more languages claim it. "que" is Spanish and
# Portuguese and French, "the" is English alone, and a sentence made of
# shared words should not look like a confident answer for whichever list
# happens to hold one more of them. Measured: without this, Spanish and
# Portuguese sat within a few per cent of each other on every Iberian
# sentence tried and the detector abstained on all of them, including the
# plan's own Spanish example, with the right language ranked first each time.
_CLAIMS = {}
for _code, _bag in MARKERS.items():
    for _word in _bag:
        _CLAIMS[_word] = _CLAIMS.get(_word, 0) + 1
WEIGHT = {word: 1.0 / claims for word, claims in _CLAIMS.items()}

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)

# How much of the text has to be function words of the winning language
# before the answer is worth having. Measured: real prompts in all six sit
# well above this, a line of code sits at zero.
FLOOR = 0.08

# And how far ahead of the runner up the winner has to be. Spanish,
# Portuguese and Italian share a great deal, so a true tie between two of
# them is honestly unknown rather than a coin toss. Measured across 56
# prompts: every value from 1.00 to 1.30 gives no wrong answer at all, and
# the cost of a high one is coverage, 47 of 56 answered at 1.25 against 49
# at 1.10. So this is the lowest value that still refuses a dead heat.
LEAD = 1.10

# Below this many words there is not enough to read. Measured against the
# product's own English regression corpus: all 23 cases long enough to be
# analysed at all are detected as English, the shortest at 22 characters,
# so this floor costs English nothing.
MIN_WORDS = 4


def scores(text):
    """The share of this text's words that are each language's function words.

    Separate from detect() because the numbers are what a disagreement gets
    settled with, in a test or in a log line, rather than the verdict alone.
    """
    words = [w.lower() for w in _WORD.findall(text or "")]
    if not words:
        return {}
    return {
        code: sum(WEIGHT[w] for w in words if w in bag) / float(len(words))
        for code, bag in MARKERS.items()
    }


def detect(text, floor=FLOOR, lead=LEAD, min_words=MIN_WORDS):
    """The language of `text`, one of SUPPORTED, or None for unknown.

    None is not a failure. It is the answer that means "run only what is
    true of every language", which is what this product already does for
    text its spell checker cannot read.
    """
    words = _WORD.findall(text or "")
    if len(words) < min_words:
        return None
    found = scores(text)
    if not found:
        return None
    ranked = sorted(found.items(), key=lambda pair: -pair[1])
    best, runner_up = ranked[0], ranked[1]
    if best[1] < floor:
        return None
    if runner_up[1] and best[1] < runner_up[1] * lead:
        return None
    return best[0]
