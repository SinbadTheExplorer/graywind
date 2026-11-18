# briefing.py
import asyncio
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import Any, Awaitable, Callable, List, Mapping, Optional

import graywind_state
import newsdesk
import orders
import push
import providers

CT = ZoneInfo("America/Chicago")


# --------------------------------------------------------------------------- #
# 1. Formatting helpers
# --------------------------------------------------------------------------- #
def fmt_money(x: float) -> str:
    """$99,584 – no cents, commas every three digits."""
    return f"${int(round(x)):,}"


def fmt_price(x: float) -> str:
    """$348.07 – two decimal places, commas."""
    return f"${x:,.2f}"


def fmt_pct(x: float) -> str:
    """0.7% – one decimal place, absolute value."""
    return f"{abs(x):.1f}%"


# --------------------------------------------------------------------------- #
# 2. Fact generation
# --------------------------------------------------------------------------- #
def facts(
    kind: str,
    snap: Optional[Mapping[str, Any]],
    news: Optional[Mapping[str, Any]],
    info_events: List[Mapping[str, Any]],
    now: datetime,
) -> List[str]:
    """Build a list of brief facts for the given kind ('close' or 'night')."""
    today_iso = now.astimezone(CT).date().isoformat()
    out: List[str] = []

    # ----- data availability -------------------------------------------------
    if snap is None or not snap.get("ok", False):
        out.append("Graywind's data is unavailable right now.")
        return out

    # ----- quiet day ---------------------------------------------------------
    decisions_total = sum(
        acct.get("decisions_today", 0) for acct in snap.get("accounts", {}).values()
    )
    if decisions_total == 0:
        out.append("Quiet day: Graywind made no decisions today.")

    # ----- account equity ----------------------------------------------------
    for acct_name, label in (("100k", "100k"), ("small", "Small")):
        acct = snap["accounts"].get(acct_name)
        if not acct:
            continue

        # Today's change exactly as Graywind's dashboard shows it.
        change = graywind_state.day_change(acct, today_iso)
        equity = acct.get("equity")
        if change:
            equity, pnl, pct = change
            if round(abs(pct), 1) == 0:
                out.append(f"{label} account: {fmt_money(equity)}, flat today.")
            else:
                direction = "up" if pnl > 0 else "down"
                out.append(f"{label} account: {fmt_money(equity)}, {direction} {fmt_pct(pct)} "
                           f"today ({fmt_money(abs(pnl))}).")
        elif equity is not None:
            out.append(f"{label} account: {fmt_money(equity)}, no update for today.")

    # ----- open positions ----------------------------------------------------
    merged: dict[str, Mapping[str, Any]] = {}
    for acct in snap["accounts"].values():
        for pos in acct.get("positions", []):
            sym = pos["symbol"]
            if sym not in merged:
                merged[sym] = {**pos, "price": (acct.get("prices") or {}).get(sym)}

    if merged:
        for sym, pos in merged.items():
            levels = [f"{name} {fmt_price(pos[name])}" for name in ("stop", "target")
                      if pos.get(name) is not None]
            # "bought at", not "from": a model read "AAPL from $348.07" as
            # AAPL trading at $348.07.
            entry = f", bought at {fmt_price(pos['entry'])}" if pos.get("entry") is not None else ""
            now_at = f", now {fmt_price(pos['price'])}" if pos.get("price") is not None else ""
            out.append(f"Holding {sym}{entry}{now_at}" + (f" ({', '.join(levels)})." if levels else "."))
    else:
        out.append("No open positions.")

    # ----- buys today ---------------------------------------------------------
    buys_seen: List[str] = []
    for acct in snap["accounts"].values():
        for b in acct.get("buys_today", []):
            if b not in buys_seen:
                buys_seen.append(b)

    if buys_seen:
        out.append(f"Bought today: {', '.join(buys_seen)}.")
    else:
        out.append("No new buys today.")

    # ----- info events --------------------------------------------------------
    for ev in info_events[:3]:
        txt = ev.get("text")
        if txt:
            out.append(txt)

    # ----- night‑only news ----------------------------------------------------
    if kind == "night":
        symbols_of_interest = set(merged.keys()) | set(snap.get("watchlist", []))
        if news is None:
            out.append("News feed unavailable.")
        else:
            items = news.get("items", [])
            # First up to 2 headlines about a held or watched symbol
            matched_symbols = set()
            for item in items:
                item_syms = set(item.get("symbols", []))
                intersect = item_syms & symbols_of_interest
                if intersect:
                    sym = next(iter(intersect))
                    out.append(
                        f'News on {sym}: "{item["title"]}" ({item["source"]}).'
                    )
                    matched_symbols.add(sym)
                    if sum(f.startswith("News on ") for f in out) >= 2:
                        break
            # Then the latest market headline
            extra = 0
            for item in items:
                if extra >= 1:
                    break
                # skip if already used
                if any(item["title"] in f for f in out):
                    continue
                out.append(
                    f'Market: "{item["title"]}" ({item["source"]}).'
                )
                extra += 1

    # ----- pending ------------------------------------------------------------
    pending = snap.get("pending", [])
    if pending:
        groups: dict = {}
        for p in pending:
            groups.setdefault((p["symbol"], p["side"]), []).append(f"#{p['issue']}")
        for (sym, side), issues in groups.items():
            what = "proposal" if len(issues) == 1 else f"{len(issues)} proposals"
            out.append(f"Waiting on you: {sym} {side} {what} ({', '.join(issues)}).")
    else:
        # If there is no pending and we haven't already added a fact that implies
        # something urgent, add a generic one.
        out.append("Nothing needs you.")

    return out


# --------------------------------------------------------------------------- #
# 3. Template fallback
# --------------------------------------------------------------------------- #
# A brief is one glance at a locked phone, like the nightly text in the
# owner's "Jarvis" reel ("31 questions answered. 14 new members. Nothing
# needs you."). Past this many characters the lock screen cuts it off.
MAX_BRIEF_CHARS = 200
_ACCOUNT_FACT = re.compile(r"^(100k|Small) account: (.*)\.$")
_DAY_PNL = re.compile(r" \(\$[\d,]+\)")


def _fit(sentences: List[str]) -> Optional[str]:
    text = " ".join(s for s in sentences if s)
    return text if len(text) <= MAX_BRIEF_CHARS else None


def template(kind: str, facts_list: List[str]) -> str:
    """The plain brief, when Johnny's own version can't be trusted.

    Same facts, packed into at most three sentences that fit a lock screen:
    the money; what moved or what is held; what needs the owner. When it
    does not fit, detail goes in this order: today's buys, the holdings,
    the dollar figures after each percentage. Money and "waiting on you"
    are never dropped. (The title already says which brief it is.)
    """
    money, moved, holding, bought, waiting, other = [], [], [], "", [], []
    nothing = False
    for fact in facts_list:
        account = _ACCOUNT_FACT.match(fact)
        if account:
            # "down 0.2% today" -> "down 0.2%"; "no update for today" stays whole.
            money.append(f"{account.group(1)} {re.sub(r'(%|flat) today', r'\1', account.group(2))}")
        elif fact.startswith("Holding "):
            holding.append(fact.split()[1].rstrip(",."))
        elif fact.startswith("Bought today: "):
            bought = "bought " + fact[len("Bought today: "):].rstrip(".")
        elif fact.startswith("Waiting on you: "):
            waiting.append(fact[len("Waiting on you: "):].rstrip("."))
        elif fact == "Nothing needs you.":
            nothing = True
        elif fact.startswith("Quiet day"):
            moved.append("Quiet day")
        elif fact.startswith(("News on ", "Market: ", "No open positions", "No new buys",
                              "News feed unavailable")):
            continue        # colour for Johnny's version; the plain one sticks to the account
        else:
            other.append(fact)          # an event ("AAPL position closed..."), or no data
    moved += [fact.rstrip(".") for fact in other]
    held = ("Holding " + ", ".join(holding)) if holding else ""
    needs = ("Waiting on you: " + "; ".join(waiting) + ".") if waiting else (
        "Nothing needs you." if nothing else "")

    def middle(*parts):
        parts = [part for part in parts if part]
        return "; ".join(parts) + "." if parts else ""

    def first(short_money=False):
        lines = [_DAY_PNL.sub("", m) for m in money] if short_money else money
        return "; ".join(lines) + "." if lines else ""

    for sentences in (
        [first(), middle(*moved, held, bought), needs],
        [first(), middle(*moved, held), needs],
        [first(), middle(*moved), needs],
        [first(True), middle(*moved), needs],
        [first(True), needs],
    ):
        text = _fit(sentences)
        if text:
            return text
    # Too much is waiting to list: say so rather than cut a figure in half.
    return _fit([first(True), "More is waiting on you than fits here: open the dashboard."]) \
        or "More is waiting on you than fits here: open the dashboard."


# --------------------------------------------------------------------------- #
# 4. Guard
# --------------------------------------------------------------------------- #
_number_re = re.compile(r"\d[\d,]*(?:\.\d+)?")
_sentence_re = re.compile(r"[.!?]+(?=\s|$)")


def _extract_numbers(text: str) -> set[str]:
    nums = set()
    for m in _number_re.finditer(text):
        n = m.group(0).replace(",", "")
        if n.endswith(".0"):
            n = n[:-2]
        nums.add(n)
    return nums


_DOWN_WORDS = re.compile(r"\b(down|lost|losing|loss|slipp\w*|fell|fall\w*|dropp?\w*|lower|red|bled|sank)\b", re.I)
_UP_WORDS = re.compile(r"\b(up|gain\w*|rose|ris\w*|climb\w*|higher|green|added)\b", re.I)
_NOTHING_NEEDS_YOU = re.compile(r"nothing (else )?needs you", re.I)


def _sentences(text: str) -> List[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def guard_ok(text: str, facts_list: List[str]) -> bool:
    """Can this version go out instead of the template?

    Every number must come from the facts, there are at most 3 sentences
    and MAX_BRIEF_CHARS characters (it has to fit a lock screen), a day's
    move keeps its direction (a loss never reads as a gain), and "nothing
    needs you" is never said while something is waiting.
    """
    if not text.strip() or len(text.strip()) > MAX_BRIEF_CHARS:
        return False
    if len(_sentence_re.findall(text)) > 3:
        return False
    facts_nums = set()
    for f in facts_list:
        facts_nums.update(_extract_numbers(f))
    if not _extract_numbers(text).issubset(facts_nums):
        return False
    for f in facts_list:
        m = re.search(r"\b(up|down) (\d[\d.]*%)", f)
        if not m:
            continue
        direction, pct = m.groups()
        for sentence in _sentences(text):
            if pct in sentence:
                wrong = _UP_WORDS if direction == "down" else _DOWN_WORDS
                right = _DOWN_WORDS if direction == "down" else _UP_WORDS
                if wrong.search(sentence) and not right.search(sentence):
                    return False
    waiting = any(f.startswith("Waiting on you") for f in facts_list)
    if waiting and _NOTHING_NEEDS_YOU.search(text):
        return False
    return True


# --------------------------------------------------------------------------- #
# 5. Compose (LLM)
# --------------------------------------------------------------------------- #
# Not PERSONA: that one is tuned for spoken answers ("open with a short
# point, then explain") and turns a text into a list of headings.
BRIEF_STYLE = (
    "You are Johnny, the owner's AI fixer: a jaded rocker ghost in the machine "
    "who runs his paper-trading bot while he gets on with life. Text him the "
    "way a calm, competent butler-AI would, with your own dry tech-noir edge: "
    "short, confident, no headings, no lists, no markdown. It is ONE glance "
    "at a locked phone: at most 3 short sentences and under 170 characters "
    "in total, no semicolons. First the money, then the single thing most "
    "worth knowing, then what needs him (or that nothing does). At most one "
    "touch of sarcasm. You may call him 'choom' once. Proposals waiting on "
    "him are separate decisions: join them with 'and', never 'or'. Use ONLY the facts "
    "given; leave out the less important ones, but never change, round or "
    "invent a number, name or quote."
)
# Said only on the second try, after a first version failed the guard.
SHORTER = ("\n\nYour last version was rejected: too long, or a figure was "
           "changed. Write it again in under 140 characters, figures exactly "
           "as given.")
RETRY_AFTER_SECONDS = 8


async def compose(
    kind: str,
    facts_list: List[str],
    ask: Optional[Callable[[str], Awaitable[str]]] = None,
    *,
    retry_after: float | None = None,
) -> str:
    """Johnny's version of the brief, or the template if he can't be trusted."""
    if ask is None:
        ask = providers.groq_answer
    what = "market-close wrap" if kind == "close" else "night brief"
    prompt = (f"{BRIEF_STYLE}\n\nWrite tonight's {what}.\n\nFacts:\n"
              + "\n".join(f"- {f}" for f in facts_list))
    if retry_after is None:
        retry_after = RETRY_AFTER_SECONDS
    # At most two replies from the model and three requests: a rate limit or
    # a blip waits and tries again, and a version the guard refused (usually
    # too long for a lock screen) gets one shorter retry.
    replies = 0
    for _ in range(3):
        try:
            raw = (await ask(prompt) or "").strip()
        except Exception:  # noqa: BLE001 -- any failure falls back to the template
            if retry_after:
                await asyncio.sleep(retry_after)
            continue
        replies += 1
        if raw and guard_ok(raw, facts_list):
            return raw
        if replies == 2:
            break
        if raw:
            prompt += SHORTER
    return template(kind, facts_list)


# --------------------------------------------------------------------------- #
# 6. Run
# --------------------------------------------------------------------------- #
def run(
    kind: str,
    now: Optional[datetime] = None,
    info_events: Optional[List[Mapping[str, Any]]] = None,
    *,
    ask: Optional[Callable[[str], Awaitable[str]]] = None,
    send: Optional[Callable[..., bool]] = None,
    snap: Optional[Mapping[str, Any]] = None,
    news: Optional[Mapping[str, Any]] = None,
) -> str:
    """Orchestrate a brief and (optionally) push it."""
    if now is None:
        now = datetime.now(timezone.utc)

    if snap is None:
        try:
            snap = graywind_state.snapshot(graywind_state.repo_path(), now)
        except Exception:
            snap = None

    if news is None:
        news = newsdesk.load()

    if info_events is None:
        info_events = []

    facts_list = facts(kind, snap, news, info_events, now)

    text = asyncio.run(compose(kind, facts_list, ask=ask))

    title = "Johnny: close wrap" if kind == "close" else "Johnny: night brief"
    # While a standing order is on, every brief's title says so: an order
    # that changes how he reaches the owner is never out of sight.
    order = orders.load(now)
    if order:
        title += f" ({orders.tag(order)})"
    dedupe_key = f"brief:{kind}:{now.astimezone(CT).date().isoformat()}"
    if send is None:
        send = push.send
    send(title, text, dedupe=dedupe_key)

    return text
