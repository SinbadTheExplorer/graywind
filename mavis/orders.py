"""Standing orders: what the owner tells Johnny, on a call, about reaching him.

    "I'm going away for five days."           -> an away order, with an end date
    "Only call me if it's over two grand."    -> what is worth a call
    "I'm home."                               -> the order is over; he recaps

Three rules hold everything else up:

* An order can turn a call into a text. It can never turn an alert into
  silence: this module only ever answers "may this ring?", and reach.py
  texts whatever may not.
* Every order ends. No end date given means DEFAULT_DAYS, and the watcher
  texts the owner when it runs out (`expire`).
* No model decides. Like avatar/dismiss.py and mood.py this is a word
  matcher, so a sentence is either plainly an order or it goes to the brain
  untouched. A missed order costs one repeat; a question mistaken for an
  order would change how he is reached, so the matcher leans towards None.

Pure stdlib. The spoken replies live here too (`say_*`), so every figure he
reads back comes from the stored order, not from what he thinks he heard.
"""
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import jsonfile

CT = ZoneInfo("America/Chicago")
DEFAULT_DAYS = 7
# Not longer than events.py keeps its log (14 days), or the "I'm home"
# recap would count from a log that has forgotten the trip's first week.
MAX_DAYS = 14
# Outside these a figure is a mishearing, not an order ("over 5 dollars").
MIN_USD, MAX_USD = 10, 1_000_000
MIN_PCT, MAX_PCT = 0.1, 50

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")

_ONES = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), start=2)}
_NUMBER_WORD = "|".join([*_ONES, *_TENS, "hundred", "thousand"])
# Digits ("2,000", "1.5") or a run of number words ("fifteen hundred"); "a"
# only directly before a multiplier or "grand" ("a grand", "a thousand").
_NUM = (rf"(?:\d[\d,]*(?:\.\d+)?|(?:an?\s+)?(?:{_NUMBER_WORD})(?:[\s-]+(?:and\s+)?(?:{_NUMBER_WORD}))*"
        r"|an?(?=\s+grand\b))")

_APOSTROPHES = re.compile(r"[‘’´`]")
_SPACES = re.compile(r"\s+")
# Keeps what a figure needs: "$", "%", and "." or "," between digits.
_PUNCT = re.compile(r"[^\w\s'$%.,]+|[.,](?!\d)")
_QUESTION_START = re.compile(
    r"^(?:(?:hey|ok|okay|so|well|and|but|johnny)\s+)*"
    r"(?:what|why|how|did|do|does|is|are|was|were|when|where|who|which|"
    r"would|could|should|can|will|if)\b")

# "I'm going away", "I'll be gone", "I'm heading out of town" -- the opener
# and the leaving word next to each other, so "I'm blown away" is not a trip.
_AWAY = re.compile(
    r"\b(?:i'm|i am|i'll be|i will be|i'm going to be|i am going to be|i'm gonna be)\s+"
    r"(?:(?:going|heading|headed|just|now)\s+)?"
    r"(?:away|gone|off the grid|out of town|on vacation|on holiday|on a trip|"
    r"leaving(?=\s+(?:for|until|till|til|town|tomorrow|today|tonight|this)\b|$)|"
    r"travelling|traveling|offline)\b")
_FOR_LENGTH = re.compile(rf"\bfor\s+({_NUM})\s+(day|week)s?\b")
_A_WEEK = re.compile(r"\bfor\s+(?:a|one|the)\s+week\b")
_COUPLE = re.compile(r"\b(?:a\s+)?couple\s+(?:of\s+)?days\b")
_FEW = re.compile(r"\b(?:a\s+)?few\s+days\b")
_UNTIL_DAY = re.compile(rf"\b(?:until|till|til)\s+({'|'.join(WEEKDAYS)})\b")
_UNTIL_TOMORROW = re.compile(r"\b(?:until|till|til)\s+tomorrow\b")
_WEEKEND = re.compile(r"\b(?:this|the)\s+weekend\b")
_SHORT_ABSENCE = re.compile(r"\b(?:hours?|minutes?|mins?|afternoon|morning|evening|tonight|"
                            r"lunch|a bit|a while|away from (?:my|the) (?:desk|computer|keyboard|phone))\b")

# "call me", "wake me", "calls only": said to him about reaching the owner.
# A bare "call" is not enough ("call up the news on Apple, up 2 percent").
_CALL_ME = re.compile(r"\b(?:(?:call|ring|phone|wake|bother|buzz)\s+me|calls?\s+only|"
                      r"only\s+calls?|no\s+calls|(?:don't|do not|never)\s+call)\b")
_NO_CALLS = re.compile(r"\b(?:(?:don't|do not|never)\s+call|no\s+calls|text\s+only|"
                       r"texts\s+only|just\s+text)\b")
_USD_PREFIX = re.compile(rf"\$\s*({_NUM})(?:\s*(k|grand|thousand)\b)?")
_WITH_UNIT = re.compile(rf"(?<![\w$.])({_NUM})\s*(k|grand|dollars?|bucks?|percent|per\s+cent|%)(?!\w)")
_HALF_PCT = re.compile(r"\bhalf\s+(?:a|of\s+a|of\s+one)\s+(?:percent|per\s+cent)\b")
_BARE = re.compile(rf"(?<![\w$.])({_NUM})(?![\w%])")

_USUAL = frozenset({"the usual", "usual", "same as always", "same as usual", "you decide",
                    "your call", "up to you", "default", "the default", "the usual rules"})
_HOME_FILLERS = frozenset({"johnny", "ok", "okay", "alright", "hey", "now", "so", "well",
                           "yeah", "please"})
_HOME_MAX_WORDS = 8
_HOME = frozenset({
    # Not a bare "I'm back": that is what people say after pausing a call,
    # and it would quietly end a trip's order.
    "i'm home", "i am home", "i'm back home", "i am back home",
    "back to normal", "back to the usual rules", "back to the usual",
    *(f"{verb} {whose} standing order{s}"
      for verb in ("cancel", "drop", "forget", "clear", "end")
      for whose in ("my", "the", "all")
      for s in ("", "s")),
})
_ASK = re.compile(r"\bstanding orders?\b|\bwhat(?:'s| is) worth calling me for\b|"
                  r"\bwhen (?:will|do|would) you call me\b")


# --------------------------------------------------------------------------- #
# Hearing
# --------------------------------------------------------------------------- #
def _normalise(text: str) -> str:
    """Lower case, straight apostrophes, "im" as "i'm", single spaces."""
    text = _APOSTROPHES.sub("'", (text or "").lower())
    text = re.sub(r"\bim\b", "i'm", text)
    return _SPACES.sub(" ", text).strip()


def _number(said: str) -> float | None:
    """'2,000', 'fifteen hundred' or 'a' (as in 'a grand') as a number."""
    said = said.strip()
    if said[:1].isdigit():
        try:
            return float(said.replace(",", ""))
        except ValueError:
            return None
    total = current = 0
    words = [w for w in re.split(r"[\s-]+", said) if w != "and"]
    for i, word in enumerate(words):
        if word in ("a", "an"):
            if i:                       # "a" only leads: "a hundred", "a grand"
                return None
            current = 1
        elif word in _ONES:
            current += _ONES[word]
        elif word in _TENS:
            current += _TENS[word]
        elif word == "hundred":
            current = (current or 1) * 100
        elif word == "thousand":
            total, current = total + (current or 1) * 1000, 0
        else:
            return None
    return float(total + current)


def _usd(value) -> dict | None:
    return {"kind": "usd", "value": float(value)} if value is not None and MIN_USD <= value <= MAX_USD else None


def _pct(value) -> dict | None:
    return {"kind": "pct", "value": float(value)} if value is not None and MIN_PCT <= value <= MAX_PCT else None


# The owner's account is called "100k": a name, never "$100,000".
_ACCOUNT_NAME = re.compile(r"\b\d+\s*k(?=\s+account\b)")


def _amount(text: str, *, bare: bool = False) -> dict | None:
    """The first believable figure with a unit: dollars or percent.

    `bare` (he has just asked) also takes a number of 100 or more with no
    unit as dollars; a small bare number stays ambiguous and is ignored.
    """
    text = _ACCOUNT_NAME.sub(" ", text)
    if _HALF_PCT.search(text):
        return _pct(0.5)
    for m in _USD_PREFIX.finditer(text):
        value = _number(m.group(1))
        found = _usd(value * 1000 if value is not None and m.group(2) else value)
        if found:
            return found
    for m in _WITH_UNIT.finditer(text):
        value, unit = _number(m.group(1)), m.group(2)
        if value is None:
            continue
        if unit in ("k", "grand"):
            found = _usd(value * 1000)
        elif unit[0] in "db":           # dollar(s), buck(s)
            found = _usd(value)
        else:
            found = _pct(value)
        if found:
            return found
    if bare:
        for m in _BARE.finditer(text):
            value = _number(m.group(1))
            if value is not None and value >= 100 and _usd(value):
                return _usd(value)
    return None


def _limit(text: str, *, expecting: bool) -> dict | None:
    """What is worth a call, or None if this sentence does not say."""
    if _QUESTION_START.match(text):
        return None                     # "How's AAPL at 230?" is a question, even when he asked
    if not expecting and not _CALL_ME.search(text):
        return None
    found = _amount(text, bare=expecting)
    if found:
        return found                    # "don't call unless it's over $2,000": the amount wins
    if _NO_CALLS.search(text):
        return {"kind": "none", "value": None}
    return None


def _away_days(text: str, today: date) -> tuple[int, bool]:
    """(days from today to the last day, was a length given)."""
    days = None
    m = _FOR_LENGTH.search(text)
    if m:
        count = _number(m.group(1))
        if count:
            days = int(count) * (7 if m.group(2) == "week" else 1)
    if days is None:
        m = _UNTIL_DAY.search(text)
        if m:       # the next such day, never today
            days = (WEEKDAYS.index(m.group(1)) - today.weekday() - 1) % 7 + 1
        elif _UNTIL_TOMORROW.search(text):
            days = 1
        elif _WEEKEND.search(text):
            days = (6 - today.weekday()) or 7
        elif _COUPLE.search(text):
            days = 2
        elif _FEW.search(text):
            days = 3
        elif _A_WEEK.search(text):
            days = 7
    if days is None:
        return DEFAULT_DAYS, False
    return max(1, min(MAX_DAYS, days)), True


def _is_home(text: str) -> bool:
    words = re.sub(r"[^\w\s']", " ", text).split()
    if len(words) > _HOME_MAX_WORDS:
        return False
    return " ".join(w for w in words if w not in _HOME_FILLERS) in _HOME


def hear(text: str, now: datetime | None = None, *, expecting: bool = False) -> dict | None:
    """Is this sentence a standing order? One intent dict, or None.

    `expecting` is True for the one sentence after he has asked "What's
    worth calling you for?": then a bare amount ("two grand") or "the usual"
    is an answer. Without it those are just words.
    """
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(CT).date()
    text = _PUNCT.sub(" ", _normalise(text))
    text = _SPACES.sub(" ", text).strip()
    if not text:
        return None

    if _is_home(text):
        return {"intent": "home"}

    m = _AWAY.search(text)
    # Not a question about a trip, not "I'm not going away", and not a short
    # absence ("away from my desk", "offline for an hour"), which would
    # otherwise become a 7-day order.
    if (m and not _QUESTION_START.match(text) and not _SHORT_ABSENCE.search(text)
            and not re.search(r"\b(?:not|never)\b|n't\b", text[:m.end()])):
        days, given = _away_days(text, today)
        return {"intent": "away", "until": (today + timedelta(days=days)).isoformat(),
                "days": days, "given": given, "limit": _limit(text, expecting=False)}

    limit = _limit(text, expecting=expecting)
    if limit:
        return {"intent": "limit", "limit": limit}
    if expecting and text.rstrip(". ") in _USUAL:
        return {"intent": "usual"}
    if _ASK.search(text):
        return {"intent": "ask"}
    return None


# --------------------------------------------------------------------------- #
# Storing
# --------------------------------------------------------------------------- #
def orders_path() -> Path:
    """Where the one order lives (read at call time, so tests can move it)."""
    return Path(os.getenv("MAVIS_ORDERS_FILE", "/var/lib/mavis/orders.json"))


def _until(order: dict) -> date:
    return date.fromisoformat(order["until"])


def _valid(raw) -> dict | None:
    """The stored order if it is well formed (whatever its dates), else None."""
    try:
        if not isinstance(raw, dict) or not isinstance(raw["set"], str):
            return None
        datetime.fromisoformat(raw["set"])
        _until(raw)
        if not isinstance(raw.get("away"), bool):
            return None
        limit = raw.get("limit")
        if limit is not None:
            kind, value = limit["kind"], limit.get("value")
            if kind == "usd":
                ok = isinstance(value, (int, float)) and not isinstance(value, bool) and _usd(value)
            elif kind == "pct":
                ok = isinstance(value, (int, float)) and not isinstance(value, bool) and _pct(value)
            else:
                ok = kind == "none"
            if not ok:
                return None
        return raw
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def _stored() -> dict | None:
    return _valid(jsonfile.read(orders_path(), None))


def _today(now: datetime | None) -> date:
    return (now or datetime.now(timezone.utc)).astimezone(CT).date()


def load(now: datetime | None = None) -> dict | None:
    """The order in force now, or None. Never raises: a broken file is no
    order, which errs towards more calls, never fewer."""
    order = _stored()
    return order if order and _today(now) <= _until(order) else None


def apply(heard: dict, now: datetime | None = None) -> dict:
    """Fold what was heard into the order in force, save it, return it."""
    now = now or datetime.now(timezone.utc)
    intent = heard.get("intent")
    if intent not in ("away", "limit", "usual"):
        raise ValueError(f"not a storable order: {intent!r}")
    with jsonfile.locked(orders_path()):
        current = load(now)
        order = dict(current) if current else {
            "set": now.isoformat(),
            "until": (_today(now) + timedelta(days=DEFAULT_DAYS)).isoformat(),
            "away": False,
            "limit": None,
        }
        if intent == "away":
            order["until"], order["away"] = heard["until"], True
            if heard.get("limit") is not None:
                order["limit"] = heard["limit"]
        elif intent == "limit":
            order["limit"] = heard["limit"]
        else:
            order["limit"] = None
        if _valid(order) is None:       # never store what load() would refuse
            raise ValueError("order would not read back")
        jsonfile.write_atomic(orders_path(), order)
    return order


def _remove() -> None:
    try:
        orders_path().unlink()
    except FileNotFoundError:
        pass


def clear() -> dict | None:
    """Remove the stored order; the order that was there (ended or not)."""
    with jsonfile.locked(orders_path()):
        order = _stored()
        _remove()
    return order


def expire(now: datetime | None = None) -> dict | None:
    """An order whose last day has passed: removed and handed back, once.

    The watcher calls this every run and texts the owner, so an order never
    ends (or lingers) without him knowing. Never raises.
    """
    try:
        with jsonfile.locked(orders_path()):
            order = _stored()
            if not order or _today(now) <= _until(order):
                return None
            _remove()
            return order
    except OSError as exc:
        # The order still stops applying on its date (load is date-based);
        # only the "it ended" text is at stake, and the next run tries again.
        print(f"orders: could not expire ({type(exc).__name__}: {exc})", file=sys.stderr)
        return None


# --------------------------------------------------------------------------- #
# Deciding
# --------------------------------------------------------------------------- #
def big(order, loss_usd: float, loss_pct: float) -> bool:
    """Has a day's loss reached the owner's line? (losses as positive numbers)"""
    limit = (order or {}).get("limit") or {}
    if limit.get("kind") == "usd":
        return loss_usd >= limit["value"]
    if limit.get("kind") == "pct":
        return loss_pct >= limit["value"]
    return False


def may_call(order, event: dict) -> bool:
    """May this event ring the phone? (False means: text it instead.)

    No order, or a trip with the usual rules: yes, as before. With a limit,
    only a loss past the owner's line rings; "texts only" rings for nothing.
    """
    limit = (order or {}).get("limit")
    if not limit:
        return True
    if limit["kind"] == "none":
        return False
    return event.get("kind") == "bigdrop"


# --------------------------------------------------------------------------- #
# Saying it back
# --------------------------------------------------------------------------- #
def limit_text(limit: dict) -> str:
    """'$2,000', '1.5%' or 'texts only'."""
    if limit["kind"] == "usd":
        return f"${int(round(limit['value'])):,}"
    if limit["kind"] == "pct":
        return f"{limit['value']:g}%"
    return "texts only"


def _rule(order: dict) -> str:
    limit = order.get("limit")
    if limit is None:
        return "usual rules"
    return "texts only" if limit["kind"] == "none" else f"calls over {limit_text(limit)}"


def tag(order: dict) -> str:
    """For a brief's title: 'away, calls over $2,000, until Sun Nov 22'."""
    until = _until(order)
    day = f"{WEEKDAYS[until.weekday()][:3].title()} {MONTHS[until.month - 1][:3]} {until.day}"
    return ", ".join((["away"] if order.get("away") else []) + [_rule(order), f"until {day}"])


def _day(order: dict) -> str:
    """'Sunday, November 22', for speech."""
    until = _until(order)
    return f"{WEEKDAYS[until.weekday()].title()}, {MONTHS[until.month - 1]} {until.day}"


def _count(n: int, thing: str) -> str:
    words = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
    return f"{words[n] if n < len(words) else n} {thing}{'' if n == 1 else 's'}"


def _rule_sentence(order: dict) -> str:
    """The rule in force, as he says it. Worded to stay off mood.py's lists:
    a read-back is not bad news, so the orb should not turn blue for it."""
    limit = order.get("limit")
    if limit is None:
        return "Usual rules on when I call."
    if limit["kind"] == "none":
        return "No calls. Whatever breaks lands on your lock screen as a text."
    return (f"I only ring you once an account sheds more than {limit_text(limit)} in a day. "
            "Everything under that comes as a text.")


def say_away(heard: dict, order: dict) -> tuple[str, bool]:
    """(what he says to an away order, is he now waiting for the limit)."""
    if heard.get("given"):
        opening = f"Understood. {_count(heard['days'], 'day').capitalize()}, through {_day(order)}."
    else:
        opening = (f"Understood. You gave me no end date, so I'll hold it "
                   f"{_count(heard['days'], 'day')}, through {_day(order)}.")
    if order.get("limit") is None:
        return f"{opening} What's worth calling you for?", True
    return f"{opening} {_rule_sentence(order)} One brief a night, so you know the wiring's still live.", False


def say_limit(order: dict) -> str:
    return (f"Got it. {_rule_sentence(order)} That holds through {_day(order)}, "
            "or until you tell me you're home.")


def say_usual(order: dict) -> str:
    return (f"Usual rules it is, through {_day(order)}. Nothing changes about when I call. "
            "One brief a night, choom.")


def say_ask(order: dict | None) -> str:
    if not order:
        return "No standing orders. Usual rules: I call when something's actually on fire."
    trip = "You're away. " if order.get("away") else ""
    return (f"{trip}{_rule_sentence(order)} That holds through {_day(order)}. "
            "Say you're home and it's gone.")


def say_home(order: dict, sent: list, waiting: list | None = None) -> str:
    """The recap: how often he reached the owner while the order was on.

    `sent` is the events created since the order began (events.since);
    `waiting` the symbols with a proposal waiting, or None if unknown.
    """
    calls = sum(1 for ev in sent if ev.get("delivery") == "call")
    texts = sum(1 for ev in sent if ev.get("delivery") == "text")
    if calls or texts:
        recap = f"While you were out: {_count(calls, 'call')}, {_count(texts, 'alert text')}."
    else:
        recap = "Quiet stretch: no calls, no alerts, just the briefs."
    if waiting:
        recap += f" Waiting on you: {', '.join(waiting)}."
    elif waiting is not None:
        recap += " Nothing's waiting on you."
    opening = "Welcome back, choom." if order.get("away") else "Done, choom."
    return f"{opening} {recap} Standing order's off. Usual rules."


def say_ended(order: dict) -> str:
    """The text the watcher sends when an order runs out on its own."""
    return (f"Your standing order ({_rule(order)}) ended {_day(order)}. "
            "Back to the usual rules on when I call.")


SAY_FAILED = ("I heard an order, but I couldn't write it down. "
              "Nothing changed: the rules are what they were. Try me again.")
