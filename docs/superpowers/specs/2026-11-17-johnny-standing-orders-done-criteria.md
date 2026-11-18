# Johnny Standing Orders: Done Criteria

**Proposed:** 2026-11-17 by Claude, while the owner slept ("think of the next evolution step and execute"). **The owner has NOT approved these yet.**
**Built by:** Tue 2026-11-17. **Done by:** Sat 2026-11-21 (the owner's phone checks). If 11/21 passes and #3 isn't done, cut #3 rather than extend.
**Step 2 of the "Jarvis" direction.** Step 1 was Johnny Reports (`2026-11-13-johnny-reports-design.md`). Not a new project.

## Why this step

The owner's north star is the "Jarvis" reel by lukebuildsai. It was watched in full on 2026-11-17 (frames and audio from the owner's screen recording). It has five beats:

| Day | What happens in the reel | Johnny today |
|---|---|---|
| 1 | Owner says he's away 5 days. Jarvis asks "What's worth calling you for?" Owner: "Only if it's over 2 grand." Jarvis: "Everything under that, I handle. I'll text you one short update every night." | **Missing.** Johnny's rules are fixed in code (1% drop, class hours). |
| 2, 3 | One line on the lock screen: "31 questions answered. 14 new members. Nothing needs you." | Built (night brief), but it is 60 to 80 words and does not fit a lock screen. |
| 4 | Jarvis calls about the one big thing, says what the owner did before ("You've never gone past 15"), and takes a spoken OK. | The call is built. Advice from past decisions and acting on a spoken OK are not. |
| 5 | "Jarvis, I'm home." | **Missing.** |

This step builds Day 1 and Day 5 and tightens Day 2/3. Day 4's advice and spoken approvals come later: they touch trades, so they wait for the owner.

## What it is

- **Set by voice, on a call, owner only.** "I'm going away for five days." "Only call me if it's over two grand" (or a percent, or "don't call, just text"). Johnny reads back exactly what he stored.
- **One safety rule: an order can turn a call into a text. It can never turn an alert into silence.** Every alert still reaches the phone.
- **Every order ends.** With no end date given, it lasts 7 days. When it ends, Johnny texts that the usual rules are back.
- **"I'm home"** gets a spoken recap of the alerts sent while the order was on, and clears it.
- **No model decides anything.** Orders are read by a word matcher, the same way goodbyes and moods are. A sentence that isn't an order goes to the brain as before.

## Criteria (stop when all three pass)

1. **He hears the order right.** On a real phone call, the owner gives an away order and a call limit in his own words, 3 times with different wording. Each time Johnny reads back the right days and the right amount, and the server's `orders.json` holds the same.
2. **The order changes calls, and nothing is lost.** With a "$2,000" order on: a test loss under $2,000 arrives as a text, and one over it arrives as "Johnny is calling". After the end date, with nobody touching anything, a test alert rings again and the owner has a text saying the order ended.
3. **"I'm home" works.** The spoken recap's counts match `events.json`, and the order is gone afterwards.

Plus one fix to step 1's own criterion ("each brief at most 3 sentences"), which failed on Mon 11/16: **every brief fits a phone lock screen**, at most 3 sentences and 200 characters, including the plain fallback.

## Out of scope (someday list)

- Advice from past decisions ("you approved 7 of the last 9 SPY buys").
- Approving a trade by spoken OK. Real orders, even on paper: needs the owner awake.
- Work shifts by voice ("I'm at work until 5"). Same machinery; add after this passes.
- A real phone number (Twilio, costs money).
