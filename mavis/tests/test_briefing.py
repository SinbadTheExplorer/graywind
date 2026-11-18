# tests/test_briefing.py
import asyncio
import re
from datetime import datetime, timezone, tzinfo
from zoneinfo import ZoneInfo
from unittest.mock import AsyncMock, Mock

import pytest

import briefing


CT = ZoneInfo("America/Chicago")
FIXED_NOW = datetime(2026, 11, 12, 15, 15, tzinfo=CT)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def dummy_snap(
    *,
    ok=True,
    decisions_total=0,
    equity_day=FIXED_NOW.date().isoformat(),
    equity=99_584.21,
    prev_equity=100_240.06,
    positions=None,
    buys_today=None,
    pending=None,
    watchlist=None,
):
    snap = {
        "ok": ok,
        "accounts": {
            "100k": {
                "equity": equity,
                "prev_equity": prev_equity,
                "equity_day": equity_day,
                # The dashboard's view of today (start-of-day based).
                "today": {"equity": equity, "pnl": round(equity - prev_equity, 2), "day": equity_day},
                "prices": {},
                "positions": positions or [],
                "buys_today": buys_today or [],
                "decisions_today": decisions_total,
            }
        },
        "watchlist": watchlist or [],
        "pending": pending or [],
    }
    return snap


# --------------------------------------------------------------------------- #
# 1. Formatting
# --------------------------------------------------------------------------- #
def test_money_and_pct_formatting():
    assert briefing.fmt_money(99_584.21) == "$99,584"
    assert briefing.fmt_price(348.07) == "$348.07"
    assert briefing.fmt_pct(-0.73) == "0.7%"


# --------------------------------------------------------------------------- #
# 2. Guard
# --------------------------------------------------------------------------- #
def test_guard_rejects_invented_number():
    facts = ["Balance is $99,584.", "Change was 0.7%."]
    txt = "Balance is $100,000."
    assert not briefing.guard_ok(txt, facts)


def test_guard_ignores_commas_and_accepts_reworded():
    facts = ["Balance is $99,584.", "Change was 0.7%."]
    txt = "Balance is $99584 and change is 0.7 percent."
    assert briefing.guard_ok(txt, facts)


def test_guard_rejects_four_sentences():
    facts = ["A.", "B.", "C.", "D."]
    txt = "One. Two. Three. Four."
    assert not briefing.guard_ok(txt, facts)


# --------------------------------------------------------------------------- #
# 3. Template fallback
# --------------------------------------------------------------------------- #
@pytest.mark.asyncio
async def test_template_used_when_model_fails(monkeypatch):
    # ask raises
    async def bad_ask(_):
        raise RuntimeError("boom")

    facts_list = ["Fact one.", "Fact two."]
    out = await briefing.compose("close", facts_list, ask=bad_ask)
    assert out == briefing.template("close", facts_list)


@pytest.mark.asyncio
async def test_template_used_when_guard_fails(monkeypatch):
    async def good_ask(_):
        return "You made $12,000 today, choom."

    facts_list = ["Balance is $99,584."]
    out = await briefing.compose("close", facts_list, ask=good_ask)
    # guard will reject because number $99,584 not present
    assert out == briefing.template("close", facts_list)


# --------------------------------------------------------------------------- #
# 4. Facts generation – quiet day
# --------------------------------------------------------------------------- #
def test_quiet_day_when_no_decisions_today(monkeypatch):
    snap = dummy_snap(decisions_total=0)
    f = briefing.facts("close", snap, None, [], FIXED_NOW)
    assert "Quiet day: Graywind made no decisions today." in f


def test_missing_state_says_data_unavailable():
    f = briefing.facts("close", None, None, [], FIXED_NOW)
    assert f == ["Graywind's data is unavailable right now."]


def test_no_update_for_today_when_equity_day_is_old():
    snap = dummy_snap(equity_day="2026-11-10")
    f = briefing.facts("close", snap, None, [], FIXED_NOW)
    # should contain the "no update for today" line
    assert any("no update for today" in s for s in f)


def test_nothing_needs_you_only_when_no_pending():
    snap = dummy_snap(pending=[])
    f = briefing.facts("close", snap, None, [], FIXED_NOW)
    assert "Nothing needs you." in f
    # make sure it's the only pending‑related fact
    assert sum("Waiting on you:" in s for s in f) == 0


# --------------------------------------------------------------------------- #
# 5. Night‑only news handling
# --------------------------------------------------------------------------- #
def test_night_brief_includes_symbol_news_first():
    snap = dummy_snap(
        positions=[{"symbol": "AAPL", "entry": 100, "stop": 95, "target": 110}],
        watchlist=["TSLA"],
    )
    news = {
        "items": [
            {
                "title": "AAPL rockets",
                "source": "Reuters",
                "symbols": ["AAPL"],
            },
            {
                "title": "TSLA slides",
                "source": "Bloomberg",
                "symbols": ["TSLA"],
            },
            {
                "title": "General market news",
                "source": "CNBC",
                "symbols": [],
            },
        ]
    }
    f = briefing.facts("night", snap, news, [], FIXED_NOW)
    # first news should be about AAPL (symbol intersect)
    assert any('News on AAPL' in s for s in f)
    # then a generic market headline
    assert any(s.startswith('Market:') for s in f)


def test_night_brief_news_unavailable():
    snap = dummy_snap()
    f = briefing.facts("night", snap, None, [], FIXED_NOW)
    assert "News feed unavailable." in f


# --------------------------------------------------------------------------- #
# 6. run() integration
# --------------------------------------------------------------------------- #
def test_run_sends_with_dedupe_key(monkeypatch):
    fake_send = Mock(return_value=True)
    fake_ask = AsyncMock(return_value="Close wrap: Fact.")
    fake_snap = dummy_snap(decisions_total=1)
    fake_news = {"items": []}
    # monkeypatch internal helpers
    monkeypatch.setattr(briefing, "newsdesk", Mock())
    monkeypatch.setattr(briefing, "push", Mock())
    # make snapshot and news return our fakes
    briefing.newsdesk.load.return_value = fake_news
    briefing.push.send = fake_send

    out = briefing.run("close", now=FIXED_NOW, ask=fake_ask, send=fake_send, snap=fake_snap, news=fake_news)

    # ensure send called with proper dedupe key
    expected_key = f"brief:close:{FIXED_NOW.date().isoformat()}"
    fake_send.assert_called_once()
    args, kwargs = fake_send.call_args
    assert kwargs["dedupe"] == expected_key
    # output should be the LLM text (guard passes)
    assert out == "Close wrap: Fact."


@pytest.fixture(autouse=True)
def _no_retry_wait(monkeypatch):
    monkeypatch.setattr(briefing, "RETRY_AFTER_SECONDS", 0)


@pytest.mark.asyncio
async def test_one_retry_after_a_failure():
    calls = []

    async def flaky(_):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("429")
        return "Up $31, choom. Nothing needs you."

    facts_list = ["100k account: $99,645, flat today.", "Up $31.", "Nothing needs you."]
    assert await briefing.compose("close", facts_list, ask=flaky) == "Up $31, choom. Nothing needs you."
    assert len(calls) == 2


def test_pending_proposals_are_merged():
    now = datetime(2026, 11, 12, 15, 15, tzinfo=briefing.CT)
    snap = {"ok": True, "watchlist": [], "accounts": {"100k": {"equity": None, "prev_equity": None,
            "equity_day": None, "positions": [], "buys_today": [], "decisions_today": 3}},
            "pending": [{"symbol": "SPY", "issue": "126", "side": "buy"},
                        {"symbol": "SPY", "issue": "127", "side": "buy"}]}
    f = briefing.facts("close", snap, None, [], now)
    assert "Waiting on you: SPY buy 2 proposals (#126, #127)." in f


def test_guard_rejects_a_loss_told_as_a_gain():
    facts = ["Small account: $9,912, down 0.7% today ($70).", "Nothing needs you."]
    assert not briefing.guard_ok("Small account's up 0.7% ($70), sitting at $9,912.", facts)
    assert briefing.guard_ok("Small account slipped 0.7% ($70) to $9,912. Nothing needs you.", facts)


def test_guard_rejects_nothing_needs_you_while_something_waits():
    facts = ["100k account: $99,645, flat today.", "Waiting on you: SPY buy proposal (#126)."]
    assert not briefing.guard_ok("Flat at $99,645. Nothing needs you, choom.", facts)
    assert briefing.guard_ok("Flat at $99,645. SPY proposal #126 is waiting on you.", facts)


def test_zero_previous_equity_is_not_a_crash():
    now = datetime(2026, 11, 12, 15, 15, tzinfo=briefing.CT)
    snap = {"ok": True, "watchlist": [], "pending": [], "accounts": {"100k": {
        "equity": 5.0, "prev_equity": 0.0, "equity_day": "2026-11-12", "positions": [],
        "buys_today": [], "decisions_today": 1}}}
    assert "100k account: $5, no update for today." in briefing.facts("close", snap, None, [], now)


def test_day_change_matches_the_dashboard_not_yesterdays_row():
    # 11/13: dashboard today_pnl -97.67 from start-of-day 99,742.32, while
    # yesterday's equity_history row (99,613.63) would say +$31.
    snap = dummy_snap(decisions_total=1)
    snap["accounts"]["100k"].update(equity=99644.65, prev_equity=99613.63, equity_day="2026-11-12",
                                    today={"equity": 99644.65, "pnl": -97.67, "day": "2026-11-12"})
    f = briefing.facts("close", snap, None, [], FIXED_NOW)
    assert "100k account: $99,645, down 0.1% today ($98)." in f


def test_holding_shows_the_current_price():
    snap = dummy_snap(decisions_total=1, positions=[
        {"symbol": "AAPL", "entry": 348.07, "shares": 1.0, "stop": 343.96, "target": 361.5}])
    snap["accounts"]["100k"]["prices"] = {"AAPL": 357.585}
    f = briefing.facts("close", snap, None, [], FIXED_NOW)
    assert "Holding AAPL, bought at $348.07, now $357.58 (stop $343.96, target $361.50)." in f


# --------------------------------------------------------------------------- #
# A brief fits a lock screen
# --------------------------------------------------------------------------- #
MONDAY_CLOSE = [      # the facts behind the 7-sentence fallback of 2026-11-16
    "100k account: $99,348, down 0.2% today ($211).",
    "Small account: $1,985, down 0.1% today ($2).",
    "Holding AAPL, bought at $348.07, now $351.76 (stop $343.96, target $361.50).",
    "Holding SERV, bought at $2.52, now $2.52 (stop $2.48, target $2.61).",
    "Bought today: SERV.",
    "Waiting on you: SPY buy 2 proposals (#128, #129).",
]


def _sentences(text):
    return len(re.findall(r"[.!?]+(?=\s|$)", text))


def test_the_plain_brief_is_three_sentences_on_one_screen():
    text = briefing.template("close", MONDAY_CLOSE)
    assert text == ("100k $99,348, down 0.2% ($211); Small $1,985, down 0.1% ($2). "
                    "Holding AAPL, SERV; bought SERV. "
                    "Waiting on you: SPY buy 2 proposals (#128, #129).")
    assert briefing.guard_ok(text, MONDAY_CLOSE)       # it passes its own guard


@pytest.mark.parametrize("facts_list", [
    MONDAY_CLOSE,
    ["Quiet day: Graywind made no decisions today.", "100k account: $99,348, flat today.",
     "No open positions.", "No new buys today.", "Nothing needs you."],
    ["Graywind's data is unavailable right now."],
    MONDAY_CLOSE[:2] + [f"Holding SYM{i}, bought at $1.00." for i in range(12)]
    + ["AAPL position closed in the 100k account.", "Bought today: A, B, C, D."]
    + [f"Waiting on you: S{i} buy proposal (#{100 + i})." for i in range(3)],
    MONDAY_CLOSE[:2] + [f"Waiting on you: SYMB{i} buy 2 proposals (#{100 + i}, #{200 + i})."
                        for i in range(9)],
])
def test_the_plain_brief_always_fits(facts_list):
    text = briefing.template("night", facts_list)
    assert text and len(text) <= briefing.MAX_BRIEF_CHARS and _sentences(text) <= 3
    for fact in facts_list:                     # what needs him is never dropped silently
        if fact.startswith("Waiting on you"):
            assert "aiting on you" in text
    if "Nothing needs you." in facts_list:
        assert "Nothing needs you." in text


def test_guard_rejects_a_brief_too_long_for_a_lock_screen():
    facts_list = ["100k account: $99,645, flat today.", "Nothing needs you."]
    long = "Flat at $99,645. " + "The grid hums along and the suits keep printing. " * 4 + "Done."
    assert _sentences(long) > 3 or len(long) > briefing.MAX_BRIEF_CHARS
    two = "Flat at $99,645, and " + "the grid hums along while the suits keep printing, " * 4 + "choom."
    assert _sentences(two) <= 3 and not briefing.guard_ok(two, facts_list)


@pytest.mark.asyncio
async def test_a_refused_version_gets_one_shorter_retry():
    prompts = []

    async def wordy_then_short(prompt):
        prompts.append(prompt)
        if len(prompts) == 1:
            return "Flat at $99,645, " + "and the grid hums along, " * 12 + "choom."
        return "Flat at $99,645. Nothing needs you."

    facts_list = ["100k account: $99,645, flat today.", "Nothing needs you."]
    out = await briefing.compose("night", facts_list, ask=wordy_then_short)
    assert out == "Flat at $99,645. Nothing needs you."
    assert len(prompts) == 2 and "under 140 characters" in prompts[1]


@pytest.mark.asyncio
async def test_two_refused_versions_fall_back_to_the_plain_brief():
    calls = []

    async def always_wrong(prompt):
        calls.append(1)
        return "You made $12,000 today."

    facts_list = ["100k account: $99,645, flat today.", "Nothing needs you."]
    out = await briefing.compose("night", facts_list, ask=always_wrong)
    assert out == "100k $99,645, flat. Nothing needs you." and len(calls) == 2


def test_a_standing_order_shows_in_the_brief_s_title(monkeypatch, tmp_path):
    import orders
    monkeypatch.setenv("MAVIS_ORDERS_FILE", str(tmp_path / "orders.json"))
    titles = []

    def send(title, text, *, dedupe):
        titles.append(title)
        return True

    kw = dict(now=FIXED_NOW, ask=AsyncMock(return_value="Flat."), send=send,
              snap=dummy_snap(decisions_total=1), news={"items": []})
    briefing.run("night", **kw)
    orders.apply(orders.hear("I'm away for 5 days, only call me if it's over 2 grand", FIXED_NOW),
                 FIXED_NOW)
    briefing.run("night", **kw)
    assert titles == ["Johnny: night brief",
                      "Johnny: night brief (away, calls over $2,000, until Tue Nov 17)"]


def test_no_update_today_stays_a_whole_phrase():
    facts_list = ["100k account: $101,000, no update for today.", "Nothing needs you."]
    assert briefing.template("night", facts_list) == \
        "100k $101,000, no update for today. Nothing needs you."


@pytest.mark.asyncio
async def test_a_blip_after_a_refused_version_still_gets_its_retry():
    calls = []

    async def ask(prompt):
        calls.append(prompt)
        if len(calls) == 1:
            return "You made $12,000 today."           # refused: invented figure
        if len(calls) == 2:
            raise RuntimeError("429")
        return "Flat at $99,645. Nothing needs you."

    facts_list = ["100k account: $99,645, flat today.", "Nothing needs you."]
    assert await briefing.compose("night", facts_list, ask=ask) == "Flat at $99,645. Nothing needs you."
    assert len(calls) == 3


@pytest.mark.asyncio
async def test_an_empty_reply_is_not_told_it_was_too_long():
    prompts = []

    async def ask(prompt):
        prompts.append(prompt)
        return "" if len(prompts) == 1 else "Flat at $99,645. Nothing needs you."

    facts_list = ["100k account: $99,645, flat today.", "Nothing needs you."]
    await briefing.compose("night", facts_list, ask=ask)
    assert briefing.SHORTER not in prompts[1]
