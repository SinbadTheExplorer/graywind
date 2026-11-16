"""Johnny's mood for one spoken sentence, read from its words.

A word list, not a model: it adds no delay and no cost, cannot fail, and
cannot change what he says. The call page colours the orb with the answer.
"neutral" means no clear signal; the page then keeps the mood he was in.
"""
import re

MOODS = ("neutral", "joy", "anger", "sadness", "fear", "disgust")

# A figure after "up"/"down" ("down 1.2 percent", "up two points").
_FIGURE = r"(?=[^.!?]{0,24}(?:\d|percent|%|points?\b|bucks\b|dollars?\b))"

# (pattern, weight). A sentence needs a total of 1.0 to count; half-weight
# words ("risk", "red") are too ordinary in market talk to decide alone.
_SIGNS = {
    "anger": [
        (r"\b(?:god)?damn(?:ed)?\b|\bhell\b|\bbastards?\b|\bcorpos?\b|\brigged\b", 1.0),
        (r"\bscrew(?:ed|ing)\b|\brobbed\b|\brobbery\b|\bliars?\b|\bcrooks?\b|\bthieves\b", 1.0),
        (r"\bfurious\b|\bpissed\b|\benraged?\b|\bidiots?\b|\bmorons?\b|\bscum\b", 1.0),
        (r"\bripp(?:ed|ing) (?:you |us |me )?off\b|\brip-?off\b", 1.0),
    ],
    "fear": [
        (r"\bcrash(?:ed|es|ing)?\b|\bplung(?:e|ed|es|ing)\b|\bcollaps(?:e|ed|es|ing)\b", 1.0),
        (r"\bpanic(?:king|ked)?\b|\bdanger(?:ous)?\b|\bwarning\b|\bmeltdown\b|\bfree ?fall\b", 1.0),
        (r"\bmargin call\b|\bwatch out\b|\bbrace\b|\bscared\b|\bafraid\b|\bworr(?:y|ied|ying)\b", 1.0),
        (r"\bnervous\b|\bcareful\b|\btrouble\b|\balarm(?:ing)?\b", 1.0),
        (r"\brisky?\b|\bvolatil(?:e|ity)\b|\bspik(?:e|ed|es|ing)\b", 0.5),
    ],
    "disgust": [
        (r"\bgarbage\b|\btrash\b|\bjunk\b|\bscams?\b|\bhyped?\b|\bpathetic\b", 1.0),
        (r"\bdisgust(?:ing|ed)?\b|\bsleazy\b|\bgross\b|\brotten\b|\bbullshit\b|\bcrap\b", 1.0),
        (r"\bfilthy?\b|\bsludge\b|\bsnake oil\b|\bvile\b|\bstinks?\b|\bunbelievable\b", 1.0),
    ],
    "sadness": [
        (r"\bloss(?:es)?\b|\blost\b|\blosing\b|\bstopped out\b|\bin the red\b", 1.0),
        (r"\bfell\b|\bdropped\b|\bslipped\b|\bsank\b|\bsorry\b|\bunfortunately\b", 1.0),
        (r"\bhurts?\b|\bstings?\b|\bbleeding\b|\bbled\b", 1.0),
        (r"\bdown\b" + _FIGURE, 1.0),
        (r"\bred\b|\brough\b|\bugly\b", 0.5),
    ],
    "joy": [
        (r"\bprofit(?:s|able)?\b|\bgain(?:s|ed)?\b|\bwon\b|\bwin(?:s|ning)?\b", 1.0),
        (r"\brall(?:y|ied|ies|ying)\b|\bpaid off\b|\bcongrat\w*\b|\bcheers\b|\bpreem\b", 1.0),
        (r"\bgood news\b|\bnice\b|\bgreat\b|\bbeautiful\b|\bexcellent\b", 1.0),
        (r"\bup\b" + _FIGURE, 1.0),
        (r"\bgreen\b|\bsolid\b|\bclean\b", 0.5),
    ],
}
_COMPILED = {mood: [(re.compile(p, re.I), w) for p, w in signs] for mood, signs in _SIGNS.items()}
# "no loss", "not bad", "didn't crash": the word right after these does not count.
_NEGATED = re.compile(r"(?:\bno|\bnot|\bnever|\bwithout|\bzero|n't|n’t)\s+(?:\w+\s+)?$", re.I)
# When two moods tie, the stronger feeling wins.
_ORDER = ("anger", "fear", "disgust", "sadness", "joy")


def mood_of(sentence: str) -> str:
    """One of MOODS for a sentence Johnny is about to say."""
    if not isinstance(sentence, str) or not sentence.strip():
        return "neutral"
    best, best_score = "neutral", 0.0
    for mood in _ORDER:
        score = 0.0
        for pattern, weight in _COMPILED[mood]:
            for hit in pattern.finditer(sentence):
                if not _NEGATED.search(sentence[:hit.start()]):
                    score += weight
        if score >= 1.0 and score > best_score:
            best, best_score = mood, score
    return best
