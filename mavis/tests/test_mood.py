import pytest

import mood


@pytest.mark.parametrize("sentence, expected", [
    ("Markets closed for the day.", "neutral"),
    ("Up 2 percent on the day, and every stop held.", "joy"),
    ("The rally paid off, choom.", "joy"),
    ("They halted trading again, the damn corpos.", "anger"),
    ("The whole thing is rigged.", "anger"),
    ("The position closed at a loss.", "sadness"),
    ("SPY is down 1.2 percent today.", "sadness"),
    ("Volatility doubled and the index is in free fall.", "fear"),
    ("Careful, that looks like a margin call.", "fear"),
    ("Another fund selling you garbage in a shiny wrapper.", "disgust"),
])
def test_reads_the_mood_of_a_sentence(sentence, expected):
    assert mood.mood_of(sentence) == expected


@pytest.mark.parametrize("sentence", [
    "Shut down the laptop and wake up early.",      # "up"/"down" with no figure
    "Risk is part of the job.",                     # a half-weight word alone
    "No loss today.",                               # negated
    "It didn't crash.",
    "That's not bad.",
])
def test_ordinary_or_negated_words_stay_neutral(sentence):
    assert mood.mood_of(sentence) == "neutral"


def test_two_half_weight_words_add_up():
    assert mood.mood_of("Risky, with volatility this high.") == "fear"


def test_the_stronger_feeling_wins_a_tie():
    assert mood.mood_of("We lost it because the game is rigged.") == "anger"


@pytest.mark.parametrize("junk", ["", "   ", None, 7, b"loss"])
def test_never_raises_and_always_names_a_mood(junk):
    assert mood.mood_of(junk) == "neutral"


def test_every_answer_is_a_known_mood():
    for text in ("up 3%", "damn", "sorry", "panic", "scam", "hello"):
        assert mood.mood_of(text) in mood.MOODS
