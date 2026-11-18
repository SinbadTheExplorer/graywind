# Johnny Standing Orders (Jarvis step 2) — Session Handoff

**Written:** 2026-11-17 (Tue, early morning CT) · **For:** the owner when they wake up, then a fresh session that commits and deploys after they say yes.

## Goal

The owner asked for the next Johnny step and for the "Jarvis" reel (lukebuildsai, saved as `~/Downloads/ScreenRecording_11-11-2026 20-34-09_1.MP4`) to be studied. The reel was watched in full: frames at 1 to 3 per second plus a local Whisper transcript. Its five beats and what Johnny already had are in the spec. The gap picked was **Day 1 and Day 5 of the reel**: giving Johnny rules by voice ("I'm away five days, only call me if it's over two grand"), and "I'm home". The step also tightens Day 2/3: the nightly text now fits a lock screen.

- Done criteria (proposed, **NOT approved**): `docs/superpowers/specs/2026-11-17-johnny-standing-orders-done-criteria.md`
- Previous handoff: `docs/superpowers/graywind-johnny-orb-handoff.md` (orb, voice, buttonless, interrupt; all deployed 11/16).

## How to resume (do this first)

1. Branch `feat/mavis-avatar`. HEAD is still `bb1ebdbf`; branch is 6 ahead of origin, unpushed. **Everything below is uncommitted.**
2. Workflow gate: the owner approves before any commit or deploy. Explain in plain language first (the summary at the end of the session does this).
3. **Next action:** owner says yes → commit → `deploy/deploy.sh` (ships HEAD only) → criterion 1 on the phone.

## Current state

**New, untracked:** `mavis/orders.py`, `mavis/tests/test_orders.py`, the spec, this handoff.
**Changed:** `briefing.py`, `call_route.py`, `conftest.py`, `events.py`, `graywind_state.py`, `jobs.py`, `reach.py`, `watch.py` and their tests.
**Tests:** 903 pass (was 742).
**Not mine, leave alone:** `.DS_Store`.

## What changed

- **Who wrote what:** `delegate` drafted `orders.py`; that draft was replaced (see below). The wiring into the call line, watcher, delivery and briefs was written directly, because it needed live tests and a real server to converge.
- **`orders.py`**: the word matcher (`hear`), the one stored order in `/var/lib/mavis/orders.json` (`load`/`apply`/`clear`/`expire`), the rules (`big`, `may_call`), and every line he says back (`say_*`). The `say_*` lines are built from the **stored** order, so a mishearing is audible. A first draft came from `delegate` (Groq). It failed 6 of 92 tests and missed real cases ("I'm blown away" counted as a trip, "$2,000" lost its comma), so it was rewritten.
- **Call line (`call_route.OrdersDesk`)**: owner only. Checks each sentence before the brain. An order is answered without a model call. After "I'm away…", the next sentence may be a bare amount ("two grand") or "the usual". Off switch without a deploy: `MAVIS_CALL_ORDERS=off` in `/var/lib/mavis/env`, then `systemctl restart mavis`. Audit log line: `event: order`, `kind`, `which`.
- **Alerts (`watch.py`, `reach.py`)**: a loss past the owner's line is a new event kind, `bigdrop`, and only that kind rings while a limit is on. Every other urgent alert is **texted, never dropped**. "Texts only" never rings. An order that runs out is announced by text once (`orders_ended`) and the usual rules come back on their own. A broken orders file means the usual rules.
- **Briefs (`briefing.py`)**: hard cap of 200 characters and 3 sentences. The prompt asks for under 170. A refused version gets one retry ("under 140"). The plain fallback is now compact. Monday's fallback was 7 sentences; the same facts now give 144 characters. While an order is on, the brief's title shows it, e.g. "Johnny: night brief (away, calls over $2,000, until Sun Nov 22)".
- **Bug fix (`graywind_state.py`)**: a proposal row with no issue number is Graywind's auto-approved tier, not something waiting on the owner. Monday's brief said "Waiting on you: SERV buy proposal (#)."
- **`jobs.py test-event --kind bigdrop`**: fires a test "past your line" alert by hand, for criterion 2.

## Verified

- **Real calls** to a local copy of the real server (Groq ears and brain, Kokoro voice), using macOS `say` recordings, 15 sentences. All heard right:
  - reel scene: "Five days, through Sunday, November 22. What's worth calling you for?" → "two grand" → "$2,000" read back
  - "out of town until Friday" + "2%"
  - "vacation for two weeks … over fifteen hundred dollars" in one breath
  - "I'm going away for a week" + "the usual"
  - "don't call me, just text"
  - "I'm home", "I'm back" and "cancel my standing orders" each cleared the file
  - "Why is the dollar going away?" and "Did you call me when it dropped 2%?" went to the brain, untouched
  - First audio 0.7 to 1.2 s after each order (no model call)
- **Briefs on Monday's real data with the live model**, 8 runs: 7 were Johnny's own version at 113 to 163 characters, 1 was the plain fallback (Groq rate limit) at 144.
- **Code review (medium) found 10 issues, all fixed with a test each:**
  - "100k account" was read as a $100,000 limit
  - a question right after "What's worth calling you for?" could be stored as a limit
  - a bare "I'm back" (what you say after a pause) ended the order; it no longer counts
  - orders could outlast the 14-day event log; the cap is now 14 days
  - "away from my desk" or "offline for an hour" became a 7-day trip; short absences are now ignored
  - the plain brief broke the phrase "no update for today"
  - a rate limit after a refused draft skipped its wait
  - `test-event --at` judged today's order instead of the order at that time
  - the "order ended" text would go out at midnight; it now waits until quiet hours end
  - two copies of the housekeeping-kind list
  Re-checked on a real call after the fixes: "Okay, I'm back" went to the brain and the order survived until "I'm home".
- **Not verified:** a real phone or real voice (criterion 1); a real alert reaching the phone under an order (criterion 2, needs a deploy); how the read-backs sound by ear.

## Caveats

- **Which server does the phone use? Check before testing.** The VPS logged no `/call` since 11/14 00:51: `audit.log` and `usage.db` were last written then, and its journal shows 0 `WebSocket /call` lines since 11/15. Yet memory records phone tests on 11/16. The Mac has no `tailscale serve`, so the phone cannot reach the Mac's old server either (`127.0.0.1:8000`, running since 11/9). Ask the owner what the 11/16 test was: an actual call, or only watching the page. Then open `ssh johnny tail -3 /var/lib/mavis/audit.log` right after a test call to confirm it landed.
- **Design question for the owner (not built):** while away, the Mon/Wed class windows still turn even a "past your line" loss into a text. A `--kind bigdrop` test run during class will text and look like a failure. Should "away" skip the class windows (keeping quiet hours)?
- **Johnny Reports criterion 1, Mon 11/16:** both briefs arrived on time (15:15 and 21:00 CT). The close brief failed the length rule (the plain fallback was 7 sentences), and both said "Waiting on you: SERV buy proposal (#)". Today's (Tue) briefs still run the old code, so they will likely fail on length again until this is deployed.

- "I'm home" with no order on goes to the brain as ordinary talk, on purpose.
- The recap counts alerts since the order was **set**, not since the trip began.
- `bigdrop` and `drop` are separate events with their own once-a-day keys. A loss crossing 1% and then the owner's line gives a text and then a call. That is intended.
- The live model sometimes wrote "#128 or #129". The prompt now says "and", but this is not re-tested.
- Groq's free tier hit its tokens-per-minute limit during testing (8,000 TPM). Only the test loop came near it; one real brief is about 1,000 tokens.

## What's next (ordered)

1. Owner reads the plain-language summary and approves or changes it, including the done criteria.
2. Commit (not `.DS_Store`), then `deploy/deploy.sh`.
3. Criterion 1: say three orders on the phone in their own words; check `ssh johnny cat /var/lib/mavis/orders.json`.
4. Criterion 2: with a $2,000 order on, run `ssh johnny 'cd /opt/mavis/mavis && sudo -u mavis env $(cat /var/lib/mavis/env | xargs) .venv/bin/python jobs.py test-event'` (expect a text) and the same with `--kind bigdrop` (expect a call).
5. Criterion 3: say "I'm home" and compare the counts with `events.json`.
6. Still open from 11/16: owner's re-test of the orb's three states, buttonless and interrupt on the phone, and sharing with friends.

## Verification idioms

- Tests: `cd mavis && .venv/bin/python -m pytest -q` (891). The full run takes about 20 s; run it once, not three times in a 120 s tool call.
- Local real server: the session scratchpad had `e2e/server.sh` (port 8771, all state in scratch, ntfy unset) and `e2e/caller.py` (WebSocket caller that sends WAVs). Recordings were made with `say -o x.aiff "…"`, then `ffmpeg -ac 1 -ar 16000 -sample_fmt s16`. Rewrite these if the scratchpad is gone.
