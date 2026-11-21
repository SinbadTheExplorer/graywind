"""The canned Johnny line catalogue.

These are the lines pre-rendered for the moments that repeat: greeting, idle,
dismissal, and the filler that covers a slow answer. Substantive answers do
not live here -- they are written live and spoken by `avatar.tts`.

Pure stdlib: it is only a catalogue, imported by the runtime and by
`scripts/pregen_lines.py`.

Toned down 2026-11-21 at the owner's request ("too cyberpunky"): still a
little sceptical of institutions, never of the listener, but no slang, no
nickname and no tech-noir imagery. The two idle lines marked below are the
owner's own wording (minus the nickname).

The phone call no longer plays a filler: the owner would rather he think in
silence (see call_route._call_canned). The fillers stay for the desktop app.
"""
import hashlib
import random

MOMENTS = ("greeting", "idle", "dismissal", "filler")

LINES = {
    "greeting": (
        "Hey. What's on your mind?",
        "I'm here. What do you need?",
        "Hey. What are we looking at today?",
        "Go ahead, I'm listening.",
        "Hi. Ask me anything.",
        "Here. What's going on?",
        "Hey. Markets, news, or something else?",
    ),
    "idle": (
        "So what are we doing today?",                 # owner's wording
        "Are we just idling then?",                     # owner's wording
        "Anything you want to go over?",
        "The market's moving whether we talk or not.",
        "I'm still here if you need me.",
        "Say the word and I'll check the numbers.",
        "Take your time.",
        "Still here. Anything on your mind?",
    ),
    "dismissal": (
        "Alright. Talk later.",
        "Okay, I'll be here if you need me.",
        "See you.",
        "Sure. Call me when something comes up.",
        "Got it. Bye for now.",
    ),
    "filler": (
        "Hang on.",
        "One second.",
        "Let me check.",
        "Give me a moment.",
        "Let me look.",
    ),
}


def slug(text: str) -> str:
    """Stable id for a line: manifest key, filename part, regeneration trigger.

    Deriving it from the text is what makes an edited line rebuild on its own.
    Bullion's equivalent cache keys on the output filename instead, so its
    docstring has to warn that editing a script means deleting the stale wav by
    hand.
    """
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def all_lines() -> list:
    """Every (moment, text) pair in catalogue order."""
    return [(moment, text) for moment in MOMENTS for text in LINES[moment]]


def pick(moment: str, exclude: str = None) -> str:
    """A line for `moment`, avoiding `exclude` so it does not repeat back to back.

    `exclude` is line text, not a slug -- callers never handle ids. When the
    moment holds only one line it is returned even if excluded: repeating
    beats saying nothing.
    """
    choices = LINES[moment]
    remaining = tuple(text for text in choices if text != exclude)
    return random.choice(remaining or choices)
