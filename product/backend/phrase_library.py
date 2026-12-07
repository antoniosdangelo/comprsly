"""The phrase library Compress refers to: every piece of padding it knows.

This is the whole "what gets cut" list in one place. To teach Compress a new
phrase, add a line here and a case to test_prompt_trim.py. Each entry is a
regular expression, matched without regard to case. English only.
"""

# Stripped from the start of a sentence, repeatedly: "Hey, so could you please".
OPENERS = [
    r"(?:hey|hi|hello)(?: there)?,?\s+",
    r"(?:so|ok|okay|well|basically),?\s+",
    r"i (?:just )?(?:wanted|want|would like|'d like) to ask if you (?:could|can|would) (?:possibly |please )?",
    r"i was (?:just )?wondering if you (?:could|can|would) (?:possibly |please )?",
    r"(?:can|could|would) you (?:please |possibly |kindly )?",
    r"i (?:would|'d) (?:really )?(?:like|love|want) (?:for )?you to ",
    r"i (?:need|want) you to ",
    r"please (?:make sure (?:that )?(?:you |to )|go ahead and )?",
    r"(?:help me|i need help)(?: to)? ",
]

# Removed anywhere in a sentence.
DROPS = [
    r"\b(?:basically|honestly|literally|obviously|actually|really|very|simply|definitely),?\s+",
    # "just" only after a pronoun: "change just the header" must keep it.
    r"(?<=\bi )just\s+|(?<=\bwe )just\s+|(?<=\byou )just\s+",
    r"\b(?:kind|sort) of\s+",
    r"\bi (?:think|believe|feel)(?: like| that)?\s+(?=\w)",
    r"\bat the end of the day,?\s*",
    r"\bto be honest,?\s*",
    r"\bas you (?:may |might )?know,?\s*",
    r"\bit would be (?:really )?(?:great|nice|good|awesome|helpful) if (?:it|you) could\s+",
    r"\bi would (?:really )?(?:appreciate it|be grateful) if you could\s+",
    r",?\s*if (?:that's|that is|it's|it is) (?:ok|okay|possible|not too much trouble)\b",
    r",?\s*\bas well\b",
]

SWAPS = [
    (r"\bmake sure that\b", "ensure"),
    (r"\bin the event that\b", "if"),
    (r"\bwith regards? to\b", "about"),
    (r"\bat this point in time\b", "now"),
    (r"\bis able to\b", "can"),
    (r"\ba (?:large|great) number of\b", "many"),
    (r"\bfor the purpose of\b", "for"),
    (r"\bin spite of the fact that\b", "although"),
]

# A whole sentence that is only a sign-off.
CLOSERS = [
    r"(?:many )?thanks?(?: you)?(?: so much| a lot| very much)?(?: in advance)?(?: for (?:your|the) help)?",
    r"i (?:really )?appreciate (?:it|your help|any help)",
    r"let me know if you have any questions",
    r"cheers|best|regards",
]
