# Johnny Reports — Session Handoff

**Written:** 2026-11-13 (Fri, ~17:30 CT) · **For:** a fresh session checking the first live days of Johnny Reports, then picking the next "Jarvis" step.

## Goal

Step 1 of the owner's "Jarvis" direction: Johnny reads Graywind's state (paper trading) and an hourly news desk, sends two short briefs a day, and decides on his own whether trouble is a text or a "Johnny is calling" push.
- Spec: `docs/superpowers/specs/2026-11-13-johnny-reports-design.md` (done criteria at the bottom)
- Plan: `docs/superpowers/plans/2026-11-13-johnny-reports.md`
- Previous handoff (cloud + security, still has open Task 9): `docs/superpowers/graywind-johnny-cloud-security-handoff.md`

## How to resume (do this first)

1. Branch `feat/mavis-avatar`, pushed through `8c00cf87`. Deployed to the VPS 2026-11-13 ~17:24 CT with `deploy/deploy.sh`.
2. `ssh johnny 'systemctl list-timers "johnny-*"'`: four timers (news hourly, watch every 15 min, brief-close Mon–Fri 15:15 CT, brief-night Mon–Fri 21:00 CT). The server clock is Berlin, so times show as CET.
3. Workflow rules: see `~/.claude/CLAUDE.md` (delegate non-security code, code-review medium, plain-language explanations, owner approval before commits and pushes).
4. **Immediate next action:** check done criterion 1 on **Mon 11/16 and Tue 11/17**. Both briefs should arrive within ±5 min, each at most 3 sentences, with every number matching the dashboard. Use `journalctl -u johnny-job@brief-close -u johnny-job@brief-night` and the push log `/var/lib/mavis/push.json`.

## What's live

- `mavis/newsdesk.py`: 4 market feeds plus a Google News search for each held or watched symbol (8 symbols max). Keeps 48 h of items in `/var/lib/mavis/news.json`. The first run returned 83 items.
- `mavis/graywind_state.py`: reads the state CSVs. Day P&L comes from `dashboard-data/status.csv` `today_pnl`, the same number the dashboard shows.
- `mavis/briefing.py`: builds the facts, has Groq write them in Johnny's voice, then checks the result: numbers must match the facts, at most 3 sentences, directions right, no "nothing needs you" while something is waiting. If the check fails, it sends a plain template instead.
- `mavis/watch.py`: urgent alerts only for a ≥1% day drop, Graywind silent for more than 90 min after 08:30 CT, or news older than 125 min. Position closes, buys and proposals wait for the brief. Replaying 10/26–11/12 gave about one urgent alert a week.
- `mavis/reach.py`: class windows (Mon/Wed 08:40–12:00, 14:30–16:00) or quiet hours (22:00–07:00) get a text, otherwise a call push. At most 3 call pushes a day. The schedule can be changed in `/var/lib/mavis/schedule.json` without a deploy.
- **Call opening:** `/johnny?event=<id>` shows an incoming-call screen. The server accepts the event only from the owner and only if it is under 24 h old, and Johnny opens the call by explaining it.
- `deploy/mavis-alert@.service`: if a job fails, the owner's phone gets one alert per job per day.

## Verified at deploy

- 702 tests pass. `OnFailure` and the `mavis-alert@…` units load.
- `jobs.py test-event --at 2026-11-18T09:00` sent a text. `jobs.py test-event` (outside class) sent a call push. The owner should confirm both arrived on the phone and that answering opened the call.

## Known caveats

- Every brief says "waiting on you: SPY buys…" until the owner approves the tier-1 double-credit fix (memory `graywind-tier1-sleeve-idle-and-unstopped`).
- The call push opens Safari, not the home-screen app, and needs Tailscale on.
- Briefs still go out on holidays and report a quiet day.

## Next "Jarvis" steps (owner's list, not started)

Real phone calls (Twilio), work shifts given by voice, trade ideas with paper trades approved by spoken OK, options analysis, a free voice-conversion test of the actor voice (the actor must stay anonymous: never write his name anywhere), a prediction scorecard, and the Bullion trigger from the VPS. Someday: Johnny as a philosopher or political predictor.
