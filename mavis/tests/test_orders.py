"""Standing orders: what Johnny hears as one, what he stores, when it ends."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import orders

CT = ZoneInfo("America/Chicago")
TUE = datetime(2026, 11, 17, 10, 0, tzinfo=CT)      # a Tuesday morning


@pytest.fixture(autouse=True)
def _orders_file(tmp_path, monkeypatch):
    monkeypatch.setenv("MAVIS_ORDERS_FILE", str(tmp_path / "orders.json"))


USD_2000 = {"kind": "usd", "value": 2000.0}


# --------------------------------------------------------------------------- #
# Hearing: going away
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("said, until, days, given", [
    ("Johnny, I'm going away for five days.", "2026-11-22", 5, True),
    # The reel's own line.
    ("Jarvis, I'm going away for 5 days. No laptop, no emails. Think you can handle it?",
     "2026-11-22", 5, True),
    ("I'll be gone for a week", "2026-11-24", 7, True),
    ("I am out of town until Friday", "2026-11-20", 3, True),
    ("I'm away till Monday.", "2026-11-23", 6, True),
    ("I'm off the grid this weekend", "2026-11-22", 5, True),
    ("I'm on vacation for two weeks", "2026-12-01", 14, True),
    ("Im leaving for a couple of days", "2026-11-19", 2, True),
    ("I'm away until tomorrow", "2026-11-18", 1, True),
    ("I'm going away", "2026-11-24", 7, False),          # no length: the default
    ("I'm away for 90 days", "2026-12-01", 14, True),    # capped at the event log's 14 days
])
def test_hears_going_away(said, until, days, given):
    heard = orders.hear(said, TUE)
    assert heard == {"intent": "away", "until": until, "days": days, "given": given,
                     "limit": None}


@pytest.mark.parametrize("said, days", [
    ("I'm going to be away for 3 days", 3),
    ("I'm gonna be away for ten days", 10),
    ("I am going on a trip for 4 days", 4),
    ("I'm heading out of town till Thursday", 2),
    ("I'm away for a few days", 3),
])
def test_more_ways_to_say_it(said, days):
    assert orders.hear(said, TUE)["days"] == days


def test_until_today_s_weekday_means_next_week():
    assert orders.hear("I'm away until Tuesday", TUE)["until"] == "2026-11-24"


def test_away_and_a_limit_in_one_breath():
    heard = orders.hear("I'm going away for 5 days, only call me if it's over 2 grand", TUE)
    assert heard["intent"] == "away" and heard["until"] == "2026-11-22"
    assert heard["limit"] == USD_2000


@pytest.mark.parametrize("said", [
    "Is the dollar going away?",
    "Are they going away for five days?",
    "The rally went away in a week.",
    "Why is Apple gone from the watchlist?",
    "What's the news?",
    "",
    "I'm blown away by that rally",            # the opener and "away" are not together
    "I'm not going away",
    "What if I'm away for 5 days?",            # a question about a trip
    "I'm leaving the stop where it is",
    "How far away is the target?",
    "I'm away from my desk",                   # a short absence is not a trip
    "I'll be offline for an hour",
    "I'm out for lunch, back this afternoon",
])
def test_talk_about_other_things_is_not_an_away_order(said):
    assert orders.hear(said, TUE) is None


# --------------------------------------------------------------------------- #
# Hearing: what is worth a call
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("said, limit", [
    ("Only call me if it's over 2 grand", USD_2000),
    ("Only call me if it's over two grand.", USD_2000),
    ("Don't call me unless it's over $2,000.", USD_2000),
    ("Call me only if the account drops more than 2 percent", {"kind": "pct", "value": 2.0}),
    ("only ring me for anything over five hundred dollars", {"kind": "usd", "value": 500.0}),
    ("Call me if it's down more than 1.5%", {"kind": "pct", "value": 1.5}),
    ("calls only over 3k", {"kind": "usd", "value": 3000.0}),
    ("Johnny, wake me only if we lose more than fifteen hundred bucks",
     {"kind": "usd", "value": 1500.0}),
    ("Don't call me, just text.", {"kind": "none", "value": None}),
    ("No calls, text only", {"kind": "none", "value": None}),
])
def test_hears_a_call_limit(said, limit):
    assert orders.hear(said, TUE) == {"intent": "limit", "limit": limit}


@pytest.mark.parametrize("said", [
    "Did you call me when it dropped 2 percent?",
    "Why did you call me about a 2 percent drop?",
    "Why is SPY down 2 percent?",
    "It's over 2 grand.",                      # no "call": not an order on its own
    "What happens if it drops over 2 grand?",
    "Call me if it's over 5 dollars",          # under the floor: not believed
    "Only call me if it drops 90 percent",     # over the ceiling: not believed
    "Is a covered call worth more than 2 percent?",
    "Why don't you just text me?",
    "Johnny, did you call me when it dropped 2 percent?",
    "Call up the news on Apple, it's up 2 percent",    # "call", but not "call me"
    "I have 2 kids so call me later",                  # "2 k..." is not 2k
])
def test_questions_and_wild_numbers_are_not_a_limit(said):
    assert orders.hear(said, TUE) is None


@pytest.mark.parametrize("said, heard", [
    # The reel's answer to "What's worth calling you for?"
    ("Only if it's over 2 grand. Anything big.", {"intent": "limit", "limit": USD_2000}),
    ("Two percent.", {"intent": "limit", "limit": {"kind": "pct", "value": 2.0}}),
    ("two thousand dollars", {"intent": "limit", "limit": USD_2000}),
    ("a grand", {"intent": "limit", "limit": {"kind": "usd", "value": 1000.0}}),
    ("Anything over $500", {"intent": "limit", "limit": {"kind": "usd", "value": 500.0}}),
    ("half a percent", {"intent": "limit", "limit": {"kind": "pct", "value": 0.5}}),
    ("don't call at all, just text me", {"intent": "limit",
                                         "limit": {"kind": "none", "value": None}}),
    ("The usual.", {"intent": "usual"}),
    ("Same as always", {"intent": "usual"}),
    ("you decide", {"intent": "usual"}),
])
def test_right_after_he_asks_a_bare_amount_is_enough(said, heard):
    assert orders.hear(said, TUE, expecting=True) == heard


@pytest.mark.parametrize("said", ["What's the news?", "How's Apple doing?", "hmm", "two"])
def test_after_he_asks_something_else_is_still_not_an_order(said):
    assert orders.hear(said, TUE, expecting=True) is None


def test_home_still_counts_while_he_waits_for_an_amount():
    assert orders.hear("I'm home", TUE, expecting=True) == {"intent": "home"}


@pytest.mark.parametrize("said", ["What's the 100k account at?", "How's AAPL at 230?",
                                  "Is two grand a lot?"])
def test_a_question_is_never_an_answer_even_right_after_he_asks(said):
    assert orders.hear(said, TUE, expecting=True) is None


def test_the_100k_account_is_a_name_not_an_amount():
    heard = orders.hear("Only call me if the 100k account drops 3 percent", TUE)
    assert heard == {"intent": "limit", "limit": {"kind": "pct", "value": 3.0}}
    assert orders.hear("100k account, 2 grand", TUE, expecting=True)["limit"] == USD_2000


def test_a_bare_amount_is_nothing_when_he_did_not_ask():
    assert orders.hear("Two percent.", TUE) is None
    assert orders.hear("The usual.", TUE) is None


# --------------------------------------------------------------------------- #
# Hearing: home, and asking what the orders are
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("said", [
    "I'm home", "Johnny, I'm home.", "Okay, I'm back home.", "I am home now",
    "Back to normal", "Back to the usual rules", "Cancel my standing orders",
    "Drop the standing order", "Forget the standing orders, Johnny",
])
def test_hears_home(said):
    assert orders.hear(said, TUE) == {"intent": "home"}


@pytest.mark.parametrize("said", [
    "When I'm back I'll check the dashboard",
    "I'm home alone and bored, what's the news?",
    "Is the market back to normal?",
    "I'm back in Apple, right?",
    "Okay, I'm back",          # said after pausing a call: must not end a trip's order
    "I'm back",
])
def test_longer_sentences_are_not_home(said):
    assert orders.hear(said, TUE) is None


@pytest.mark.parametrize("said", [
    "What are my standing orders?", "What's my standing order", "Any standing orders?",
    "What's worth calling me for?", "When will you call me?", "When do you call me",
])
def test_hears_a_question_about_the_orders(said):
    assert orders.hear(said, TUE) == {"intent": "ask"}


# --------------------------------------------------------------------------- #
# Storing
# --------------------------------------------------------------------------- #
def test_nothing_stored_means_no_order():
    assert orders.load(TUE) is None


def test_away_then_a_limit_make_one_order():
    orders.apply(orders.hear("I'm going away for five days", TUE), TUE)
    order = orders.apply(orders.hear("Only if it's over 2 grand", TUE, expecting=True),
                         TUE + timedelta(seconds=20))
    assert order == orders.load(TUE)
    assert order["away"] is True and order["until"] == "2026-11-22"
    assert order["limit"] == USD_2000
    assert datetime.fromisoformat(order["set"]) == TUE     # when the order began


def test_a_limit_alone_lasts_seven_days_and_is_not_away():
    order = orders.apply({"intent": "limit", "limit": USD_2000}, TUE)
    assert order["away"] is False and order["until"] == "2026-11-24"


def test_the_usual_keeps_the_trip_and_no_limit():
    orders.apply(orders.hear("I'm going away for five days", TUE), TUE)
    order = orders.apply({"intent": "usual"}, TUE)
    assert order["away"] is True and order["limit"] is None


def test_a_new_away_order_keeps_the_limit_already_given():
    orders.apply({"intent": "limit", "limit": USD_2000}, TUE)
    order = orders.apply(orders.hear("I'm away until Friday", TUE), TUE)
    assert order["until"] == "2026-11-20" and order["limit"] == USD_2000


def test_an_order_holds_through_its_last_day_then_is_gone():
    orders.apply(orders.hear("I'm going away for five days", TUE), TUE)
    last_night = datetime(2026, 11, 22, 23, 59, tzinfo=CT)
    assert orders.load(last_night) is not None
    assert orders.load(last_night + timedelta(minutes=2)) is None


def test_expire_hands_back_an_ended_order_exactly_once():
    orders.apply(orders.hear("I'm going away for five days", TUE), TUE)
    assert orders.expire(TUE) is None                       # still running
    after = datetime(2026, 11, 23, 8, 0, tzinfo=CT)
    ended = orders.expire(after)
    assert ended["until"] == "2026-11-22"
    assert orders.expire(after) is None
    assert orders.load(TUE) is None                         # really removed


def test_clear_returns_what_it_removed():
    assert orders.clear() is None
    orders.apply({"intent": "limit", "limit": USD_2000}, TUE)
    assert orders.clear()["limit"] == USD_2000
    assert orders.load(TUE) is None


@pytest.mark.parametrize("junk", ["{not json", "[]", '{"until": 5}', '{"until": "soon"}',
                                  '{"until": "2026-11-22", "limit": {"kind": "usd"}}'])
def test_a_broken_file_is_no_order_never_a_crash(tmp_path, junk):
    (tmp_path / "orders.json").write_text(junk)
    assert orders.load(TUE) is None
    assert orders.expire(TUE) is None


# --------------------------------------------------------------------------- #
# Deciding
# --------------------------------------------------------------------------- #
def _order(limit, away=True):
    return {"set": TUE.isoformat(), "until": "2026-11-22", "away": away, "limit": limit}


def test_big_is_at_or_past_the_owner_s_line():
    usd = _order(USD_2000)
    assert orders.big(usd, 2000.0, 0.4) is True
    assert orders.big(usd, 1999.99, 9.0) is False
    pct = _order({"kind": "pct", "value": 2.0})
    assert orders.big(pct, 10.0, 2.0) is True
    assert orders.big(pct, 5000.0, 1.9) is False
    assert orders.big(_order({"kind": "none", "value": None}), 1e9, 99.0) is False
    assert orders.big(_order(None), 1e9, 99.0) is False
    assert orders.big(None, 1e9, 99.0) is False


def test_only_a_big_drop_may_ring_while_a_limit_is_on():
    drop, big, silent = ({"kind": k} for k in ("drop", "bigdrop", "silent"))
    assert all(orders.may_call(None, ev) for ev in (drop, big, silent))
    assert all(orders.may_call(_order(None), ev) for ev in (drop, big, silent))   # away, usual rules
    limited = _order(USD_2000)
    assert orders.may_call(limited, big) is True
    assert orders.may_call(limited, drop) is False
    assert orders.may_call(limited, silent) is False
    assert orders.may_call(_order({"kind": "none", "value": None}), big) is False


def test_an_ended_order_is_found_whatever_today_s_real_date_is():
    """expire() must not depend on the wall clock: an order that ended long
    ago is still handed back (and so announced) on the next watch run."""
    long_ago = datetime(2020, 3, 2, 9, 0, tzinfo=CT)
    orders.apply({"intent": "limit", "limit": USD_2000}, long_ago)
    assert orders.load() is None
    assert orders.expire()["until"] == "2020-03-09"
    assert orders.expire() is None


def test_apply_refuses_what_is_not_an_order():
    with pytest.raises(ValueError):
        orders.apply({"intent": "home"}, TUE)
    with pytest.raises(ValueError):
        orders.apply({"intent": "limit", "limit": {"kind": "usd", "value": 3.0}}, TUE)
    assert orders.load(TUE) is None


# --------------------------------------------------------------------------- #
# Saying it back
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("limit, text", [
    (USD_2000, "$2,000"),
    ({"kind": "usd", "value": 1500.0}, "$1,500"),
    ({"kind": "pct", "value": 2.0}, "2%"),
    ({"kind": "pct", "value": 1.5}, "1.5%"),
])
def test_limit_text(limit, text):
    assert orders.limit_text(limit) == text


def test_tag_for_the_brief_s_title():
    assert orders.tag(_order(USD_2000)) == "away, calls over $2,000, until Sun Nov 22"
    assert orders.tag(_order({"kind": "pct", "value": 2.0}, away=False)) == \
        "calls over 2%, until Sun Nov 22"
    assert orders.tag(_order({"kind": "none", "value": None})) == \
        "away, texts only, until Sun Nov 22"
    assert orders.tag(_order(None)) == "away, usual rules, until Sun Nov 22"


def test_he_reads_back_the_stored_days_and_amount():
    heard = orders.hear("I'm going away for five days", TUE)
    said, waiting = orders.say_away(heard, orders.apply(heard, TUE))
    assert waiting is True
    assert said == ("Understood. Five days, through Sunday, November 22. "
                    "What's worth calling you for?")
    order = orders.apply(orders.hear("Only if it's over 2 grand", TUE, expecting=True), TUE)
    assert "$2,000" in orders.say_limit(order) and "Sunday, November 22" in orders.say_limit(order)


def test_no_end_date_is_said_out_loud():
    heard = orders.hear("I'm going away", TUE)
    said, _ = orders.say_away(heard, orders.apply(heard, TUE))
    assert "no end date" in said and "seven days" in said and "Tuesday, November 24" in said


def test_one_breath_order_does_not_ask_again():
    heard = orders.hear("I'm away for 5 days, only call me if it's over 2 grand", TUE)
    said, waiting = orders.say_away(heard, orders.apply(heard, TUE))
    assert waiting is False and "$2,000" in said and "?" not in said


def test_the_recap_counts_calls_and_texts():
    order = _order(USD_2000)
    sent = [{"delivery": "call"}, {"delivery": "text"}, {"delivery": "text"},
            {"delivery": "brief"}, {"delivery": None}]
    said = orders.say_home(order, sent, ["SPY"])
    assert "one call, two alert texts" in said and "Waiting on you: SPY." in said
    quiet = orders.say_home(order, [], [])
    assert "no calls, no alerts" in quiet and "Nothing's waiting on you." in quiet
    assert "waiting" not in orders.say_home(order, [], None).lower()     # unknown: say nothing
    assert said.startswith("Welcome back, choom.")
    assert orders.say_home(_order(USD_2000, away=False), [], []).startswith("Done, choom.")


def test_asking_with_and_without_an_order():
    assert "No standing orders" in orders.say_ask(None)
    said = orders.say_ask(_order(USD_2000))
    assert "$2,000" in said and "Sunday, November 22" in said and said.startswith("You're away.")


def test_read_backs_do_not_colour_the_orb():
    """A read-back is not bad news: none of these lines should trip mood.py."""
    import mood
    limited, texts_only, usual = (_order(USD_2000), _order({"kind": "none", "value": None}),
                                  _order(None))
    heard = {"days": 5, "given": True}
    lines = [orders.say_limit(limited), orders.say_limit(texts_only), orders.say_usual(usual),
             orders.say_ask(limited), orders.say_ask(None), orders.say_away(heard, limited)[0],
             orders.say_away(heard, usual)[0], orders.say_home(limited, [], []),
             orders.SAY_FAILED]
    from avatar.speech import SentenceCutter
    for line in lines:
        cutter = SentenceCutter()
        for sentence in cutter.push(line) + cutter.flush():
            assert mood.mood_of(sentence) == "neutral", sentence
