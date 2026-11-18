"""Johnny's watcher: what counts as urgent, and that nothing is lost or repeated."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

import events
import watch

CT = ZoneInfo("America/Chicago")
THU_10AM = datetime(2026, 11, 12, 10, 0, tzinfo=CT)


def snap(*, equity=99584.21, prev=100240.06, day="2026-11-12", positions=("AAPL",),
         last_decision=None, missing=(), ok=True):
    acct = {"equity": equity, "prev_equity": prev, "equity_day": day,
            "today": {"equity": equity, "pnl": round(equity - prev, 2), "day": day}, "prices": {},
            "positions": [{"symbol": s, "entry": 1.0, "shares": 1.0, "stop": None, "target": None}
                          for s in positions],
            "buys_today": [], "blocked_today": 0, "decisions_today": 5, "missing": list(missing)}
    return {"ok": ok, "accounts": {"100k": acct}, "pending": [], "watchlist": [],
            "last_decision": last_decision or THU_10AM - timedelta(minutes=10)}


def fresh_news(now):
    return {"generated_at": (now - timedelta(minutes=5)).isoformat(), "items": []}


class Deliveries(list):
    def __call__(self, event, now):
        self.append(event)
        events.mark([event["id"]], "text")
        return "text"


def run(now, deliver=None, **kw):
    kw.setdefault("snap", snap())
    kw.setdefault("news", fresh_news(now))
    return watch.run(now, deliver=deliver if deliver is not None else Deliveries(), **kw)


def test_first_run_only_saves_baseline():
    out = Deliveries()
    assert run(THU_10AM, out, snap=snap(equity=50000.0, prev=100000.0)) == []
    assert out == []


def test_one_percent_drop_is_urgent_once_a_day():
    run(THU_10AM)
    out = Deliveries()
    s = snap(equity=98000.0, prev=100000.0)
    run(THU_10AM, out, snap=s)
    run(THU_10AM + timedelta(minutes=15), out, snap=s)
    assert [e["kind"] for e in out] == ["drop"]
    assert out[0]["text"] == "100k account is down 2.0% today ($2,000), now $98,000."


def test_small_drop_is_not_urgent():
    run(THU_10AM)
    out = Deliveries()
    run(THU_10AM, out)          # -0.65%
    assert out == []


def test_silent_graywind_only_in_market_hours():
    at = THU_10AM + timedelta(minutes=30)      # 2 h after open, decided at 08:00
    run(THU_10AM)
    out = Deliveries()
    run(at, out, snap=snap(last_decision=THU_10AM - timedelta(hours=2)))
    assert [e["kind"] for e in out] == ["silent"]

    after_close = datetime(2026, 11, 12, 16, 0, tzinfo=CT)
    thanksgiving = datetime(2026, 11, 26, 10, 0, tzinfo=CT)
    for when in (after_close, thanksgiving):
        later = Deliveries()
        run(when, later, snap=snap(last_decision=when - timedelta(hours=5)))
        assert later == []


def test_early_close_day():
    assert watch.market_open_now(datetime(2026, 11, 27, 11, 0, tzinfo=CT))
    assert not watch.market_open_now(datetime(2026, 11, 27, 13, 0, tzinfo=CT))


def test_stale_news_is_urgent_once_a_day():
    run(THU_10AM)
    out = Deliveries()
    old = {"generated_at": (THU_10AM - timedelta(hours=3)).isoformat(), "items": []}
    one_missed = {"generated_at": (THU_10AM - timedelta(minutes=90)).isoformat(), "items": []}
    run(THU_10AM, out, news=one_missed)
    assert out == []      # one missed hourly run is not worth a call
    run(THU_10AM, out, news=old)
    run(THU_10AM + timedelta(minutes=15), out, news=old)
    assert [e["kind"] for e in out] == ["news_stale"]


def test_closed_position_is_info_not_delivered():
    run(THU_10AM)
    out = Deliveries()
    assert run(THU_10AM + timedelta(minutes=15), out, snap=snap(positions=())) == []   # wait a run
    new = run(THU_10AM + timedelta(minutes=30), out, snap=snap(positions=()))
    assert out == []
    assert [e["text"] for e in new] == ["AAPL position closed in the 100k account."]
    assert [e["kind"] for e in events.pending_info()] == ["closed"]
    assert run(THU_10AM + timedelta(minutes=45), out, snap=snap(positions=())) == []


def test_a_half_synced_positions_file_is_not_a_close():
    run(THU_10AM)
    run(THU_10AM + timedelta(minutes=15), snap=snap(positions=()))     # header-only blip
    assert run(THU_10AM + timedelta(minutes=30)) == []                 # AAPL is back
    assert events.pending_info() == []


def test_market_open_is_not_silence():
    open_ = datetime(2026, 11, 12, 8, 30, tzinfo=CT)
    yesterday = datetime(2026, 11, 11, 14, 45, tzinfo=CT)
    run(open_, snap=snap(last_decision=yesterday))
    out = Deliveries()
    run(open_ + timedelta(minutes=30), out, snap=snap(last_decision=yesterday))
    assert out == []
    run(open_ + timedelta(minutes=90), out, snap=snap(last_decision=yesterday))
    assert out == []                          # 90 is still normal
    run(open_ + timedelta(minutes=105), out, snap=snap(last_decision=yesterday))
    assert [e["kind"] for e in out] == ["silent"]
    assert "105 minutes" in out[0]["text"]


def test_zero_previous_equity_is_not_a_crash():
    run(THU_10AM)
    assert run(THU_10AM, snap=snap(equity=5.0, prev=0.0)) == []


def test_unreadable_positions_file_is_not_a_close():
    run(THU_10AM)
    new = run(THU_10AM + timedelta(minutes=15), snap=snap(positions=(), missing=("positions.csv",)))
    assert new == []


def test_a_failed_delivery_is_retried_on_the_next_run():
    run(THU_10AM)

    def broken(event, now):
        raise RuntimeError("ntfy down")

    s = snap(equity=98000.0, prev=100000.0)
    with pytest.raises(RuntimeError):
        run(THU_10AM, broken, snap=s)
    out = Deliveries()
    run(THU_10AM + timedelta(minutes=15), out, snap=s)
    assert [e["kind"] for e in out] == ["drop"]
    again = Deliveries()
    run(THU_10AM + timedelta(minutes=30), again, snap=s)
    assert again == []


def test_delivery_failure_still_saves_baseline():
    run(THU_10AM)

    def broken(event, now):
        raise RuntimeError("ntfy down")

    with pytest.raises(RuntimeError):
        run(THU_10AM, broken, snap=snap(equity=98000.0, prev=100000.0, positions=()))
    # The first sighting of the close was saved despite the failure: the
    # next run confirms it, and the one after doesn't repeat it.
    assert len(run(THU_10AM + timedelta(minutes=15), snap=snap(positions=()))) == 1
    assert run(THU_10AM + timedelta(minutes=30), snap=snap(positions=())) == []


# --------------------------------------------------------------------------- #
# Standing orders
# --------------------------------------------------------------------------- #
import orders

USD_2000 = {"kind": "usd", "value": 2000.0}


def test_under_an_order_a_loss_crosses_one_percent_then_the_owner_s_line():
    """-1.5% is the usual 'drop' (a text under the order); when the same
    day's loss passes $2,000 a separate 'bigdrop' fires, once."""
    orders.apply({"intent": "limit", "limit": USD_2000}, THU_10AM)
    run(THU_10AM)
    out = Deliveries()
    run(THU_10AM, out, snap=snap(equity=98500.0, prev=100000.0))
    run(THU_10AM + timedelta(minutes=15), out, snap=snap(equity=97900.0, prev=100000.0))
    run(THU_10AM + timedelta(minutes=30), out, snap=snap(equity=97000.0, prev=100000.0))
    assert [e["kind"] for e in out] == ["drop", "bigdrop"]
    assert out[1]["text"] == ("100k account is down 2.1% today ($2,100), now $97,900. "
                              "That's past your $2,000 line.")


def test_a_line_under_one_percent_fires_on_its_own():
    orders.apply({"intent": "limit", "limit": {"kind": "usd", "value": 500.0}}, THU_10AM)
    run(THU_10AM)
    out = Deliveries()
    run(THU_10AM, out)                      # -0.65%, $656: under 1%, past $500
    assert [e["kind"] for e in out] == ["bigdrop"]


def test_a_percent_line_works_the_same():
    orders.apply({"intent": "limit", "limit": {"kind": "pct", "value": 3.0}}, THU_10AM)
    run(THU_10AM)
    out = Deliveries()
    run(THU_10AM, out, snap=snap(equity=98000.0, prev=100000.0))
    run(THU_10AM + timedelta(minutes=15), out, snap=snap(equity=96900.0, prev=100000.0))
    assert [e["kind"] for e in out] == ["drop", "bigdrop"]
    assert out[1]["text"].endswith("That's past your 3% line.")


def test_without_an_order_nothing_changes():
    run(THU_10AM)
    out = Deliveries()
    run(THU_10AM, out, snap=snap(equity=90000.0, prev=100000.0))
    assert [e["kind"] for e in out] == ["drop"]


def test_an_order_that_runs_out_is_announced_once():
    orders.apply({"intent": "limit", "limit": USD_2000}, THU_10AM)     # through Nov 19
    run(THU_10AM)
    last_day = datetime(2026, 11, 19, 10, 0, tzinfo=CT)
    out = Deliveries()
    run(last_day, out, snap=snap(day="2026-11-19", last_decision=last_day))
    assert out == []
    midnight = datetime(2026, 11, 20, 0, 5, tzinfo=CT)
    run(midnight, out, snap=snap(day="2026-11-20", last_decision=midnight))
    assert out == []                                  # not in quiet hours: waits for the morning
    assert orders.load(midnight) is None              # ...but it already stopped applying
    day_after = datetime(2026, 11, 20, 10, 0, tzinfo=CT)
    kw = dict(snap=snap(day="2026-11-20", last_decision=day_after))
    run(day_after, out, **kw)
    run(day_after + timedelta(minutes=15), out, **kw)
    assert [e["kind"] for e in out] == ["orders_ended"]
    assert out[0]["text"] == ("Your standing order (calls over $2,000) ended Thursday, "
                              "November 19. Back to the usual rules on when I call.")
    assert orders.load(day_after) is None
