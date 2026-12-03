"""The language detector, against the prompts it was chosen on.

Three corpora, kept apart on purpose:

  PLAN      the sentences the multilingual plan measured, which is where the
            Italian misfire and the Spanish translation bug were found.
  SHORT     two and three word prompts and ones with English identifiers
            inside another language, which is what a prompt box really holds
            and what every library tried got wrong.
  HELD_OUT  written AFTER the word lists in language.py were finished, so
            nothing in them steered a single word of it.

The rule the whole thing is measured by: a wrong answer is expensive and an
unknown one is free. Unknown already means something safe in this product,
the structural rules only, which is what a non-English user gets today. So
these tests allow unknown everywhere and allow wrong nowhere.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import language

PLAN = [
    ("en", "please fix teh code and and tell me whats wrong"),
    ("en", "can you review this python script and explain what it does"),
    ("en", "write me a function that reads a csv file and returns a dict"),
    ("en", "why is my test failing"),
    ("es", "por favor arregla este codigo y dime que esta mal, gracias"),
    ("es", "me preguntaba si podrias ayudarme a revisar este script de python"),
    ("es", "escribe una funcion que lea un archivo csv y devuelva un diccionario"),
    ("es", "por que falla mi test"),
    ("pt", "por favor corrija este codigo e me diga o que esta errado, obrigado"),
    ("pt", "voce pode revisar este script e explicar o que ele faz"),
    ("pt", "escreva uma funcao que leia um arquivo csv e retorne um dicionario"),
    ("fr", "je voudrais que tu corriges ce code et que tu expliques ce qui ne va pas"),
    ("fr", "peux tu relire ce script python et me dire ce qu il fait"),
    ("fr", "ecris une fonction qui lit un fichier csv et renvoie un dictionnaire"),
    ("de", "bitte korrigiere diesen code und erklaere mir was nicht stimmt"),
    ("de", "kannst du dieses python skript pruefen und erklaeren was es macht"),
    ("de", "schreibe eine funktion die eine csv datei liest und ein dict zurueckgibt"),
    ("it", "per favore correggi questo codice e spiegami cosa non va, grazie"),
    ("it", "puoi rivedere questo script python e dirmi cosa fa"),
    ("it", "scrivi una funzione che legge un file csv e restituisce un dizionario"),
]

HELD_OUT = [
    ("en", "i need a short summary of this document for my manager"),
    ("en", "what is the difference between a list and a tuple"),
    ("en", "my build keeps breaking on the second step and i dont know why"),
    ("es", "necesito un resumen corto de este documento para mi jefe"),
    ("es", "cual es la diferencia entre una lista y una tupla"),
    ("es", "mi compilacion falla en el segundo paso y no se por que"),
    ("pt", "preciso de um resumo curto deste documento para o meu chefe"),
    ("pt", "qual eh a diferenca entre uma lista e uma tupla"),
    ("pt", "a minha compilacao falha no segundo passo e nao sei porque"),
    ("fr", "j ai besoin d un resume court de ce document pour mon responsable"),
    ("fr", "quelle est la difference entre une liste et un tuple"),
    ("fr", "ma compilation echoue a la deuxieme etape et je ne sais pas pourquoi"),
    ("de", "ich brauche eine kurze zusammenfassung dieses dokuments fuer meinen chef"),
    ("de", "was ist der unterschied zwischen einer liste und einem tupel"),
    ("de", "mein build bricht beim zweiten schritt ab und ich weiss nicht warum"),
    ("it", "ho bisogno di un breve riassunto di questo documento per il mio capo"),
    ("it", "qual eh la differenza tra una lista e una tupla"),
    ("it", "la mia compilazione fallisce al secondo passo e non so perche"),
]

TOO_SHORT = [
    "fix it",
    "refactor this",
    "arregla el bug",
    "mach das kuerzer",
    "corrige ca",
    "cosa non va",
]


class ItIsNeverWrong(unittest.TestCase):
    """The property the detector was chosen for. lingua got four of these
    wrong and langdetect three, both at a size or a speed this product would
    have had to pay for."""

    def no_wrong_answer(self, cases):
        wrong = [
            (want, language.detect(text), text)
            for want, text in cases
            if language.detect(text) not in (want, None)
        ]
        self.assertEqual([], wrong)

    def test_not_on_the_prompts_the_plan_measured(self):
        self.no_wrong_answer(PLAN)

    def test_not_on_sentences_it_has_never_seen(self):
        self.no_wrong_answer(HELD_OUT)

    def test_not_on_short_or_code_mixed_prompts(self):
        self.no_wrong_answer(
            [
                ("es", "revisa mi funcion get_user_data y dime si el return esta mal"),
                ("de", "pruefe meine funktion get_user_data und sag mir ob der return falsch ist"),
            ]
        )


class AndItAnswersMostOfThem(unittest.TestCase):
    """Never wrong is easy to get by always abstaining, so coverage is
    pinned too. These numbers are what the current lists and floors give."""

    def answered(self, cases):
        return sum(1 for want, text in cases if language.detect(text) == want)

    def test_it_gets_every_held_out_sentence(self):
        self.assertEqual(len(HELD_OUT), self.answered(HELD_OUT))

    def test_it_gets_all_but_one_of_the_plan_s(self):
        """The one it abstains on is five words of Spanish that is also
        almost Portuguese. Abstaining there is the honest answer."""
        self.assertGreaterEqual(self.answered(PLAN), len(PLAN) - 1)


class WhatItRefusesToGuess(unittest.TestCase):
    def test_a_prompt_too_short_to_read_is_unknown(self):
        for text in TOO_SHORT:
            self.assertIsNone(language.detect(text), text)

    def test_nothing_at_all_is_unknown(self):
        for text in ("", "   ", None, "123 456", "!!!"):
            self.assertIsNone(language.detect(text))

    def test_a_line_of_code_is_unknown(self):
        self.assertIsNone(language.detect("df = pd.read_csv(path, sep=';')"))

    def test_a_dead_heat_is_unknown_rather_than_a_coin_toss(self):
        """Two languages within the lead of each other is not an answer. Built
        by hand rather than hunted for in a corpus, so the rule is tested and
        not the luck of a sentence."""
        tie = "the el the el the el"
        self.assertIsNone(language.detect(tie))


class SharedWordsCountForLess(unittest.TestCase):
    """Why Spanish and Portuguese stopped tying. Without this, every Iberian
    sentence tried came back unknown with the right language ranked first,
    because the words they share outnumbered the words they do not."""

    def test_a_word_three_languages_claim_is_worth_a_third(self):
        claimed = [code for code, bag in language.MARKERS.items() if "que" in bag]
        self.assertGreater(len(claimed), 1, claimed)
        self.assertAlmostEqual(1.0 / len(claimed), language.WEIGHT["que"])

    def test_a_word_only_english_claims_is_worth_all_of_it(self):
        self.assertEqual(1.0, language.WEIGHT["the"])

    def test_every_marker_has_a_weight(self):
        for bag in language.MARKERS.values():
            for word in bag:
                self.assertIn(word, language.WEIGHT)


class TheListsThemselves(unittest.TestCase):
    def test_every_supported_language_has_one(self):
        self.assertEqual(set(language.SUPPORTED), set(language.MARKERS))

    def test_none_of_them_is_thin_enough_to_be_an_accident(self):
        for code, bag in language.MARKERS.items():
            self.assertGreater(len(bag), 60, code)

    def test_they_are_function_words_and_not_the_test_corpus(self):
        """An earlier version of these lists held the corpus's own verbs,
        which is how it scored so well. These are the words that stay the
        same whatever the prompt is about, so a rule of thumb: nothing in
        them should be longer than a short function word."""
        for code, bag in language.MARKERS.items():
            long_ones = sorted(w for w in bag if len(w) > 9)
            self.assertEqual([], long_ones, "%s: %s" % (code, long_ones))

    def test_scores_add_up_to_what_detect_decided(self):
        text = "por favor arregla este codigo y dime que esta mal, gracias"
        ranked = sorted(language.scores(text).items(), key=lambda kv: -kv[1])
        self.assertEqual("es", ranked[0][0])
        self.assertEqual("es", language.detect(text))


if __name__ == "__main__":
    unittest.main()
