# Johnny Orb (call page face + mood colours) — Session Handoff

**Written:** 2026-11-16 (Mon) · **For:** a fresh session that gets the owner's "accept", then commits, deploys and runs the phone test of the orb.

## Goal

Johnny's call page showed a 3D Keanu model whose jaw kept clipping (owner rated the animation 3/10). On 2026-11-16 the owner decided the model no longer fits and asked for a "Jarvis"-style cyberpunk orb, then for the orb's colour to follow Johnny's emotion (anger red, joy yellow). The orb is built and wired into the real call page locally. It is **not committed and not deployed**.

The owner's north star is still the "Jarvis" reel by lukebuildsai (no face, briefs you, calls only when something matters). The orb is the look; the hub features are the point.

- Spec: none written for the orb. The design was agreed in conversation.
- Plan: none written. The work was small enough to run inline.
- Progress ledger (recovery map): Claude's memory files `project-johnny-hub-v1.md` and `johnny-voice-decision-2026-11-16.md` in `~/.claude/projects/-Users-thanhnguyen/memory/`.
- Previous handoff: `docs/superpowers/graywind-johnny-reports-handoff.md` (Johnny Reports, live since 11/13). Read it only for the brief/alert system.

**Proposed done criteria (the owner has NOT explicitly approved these):**
1. On the owner's phone and Mac, a call shows the orb and never the Keanu model, and stays smooth for a 5-minute call.
2. Someone who hasn't been told can name the three states (listening, thinking, speaking) by watching.
3. The owner rates the look 7/10 or higher.

## How to resume (do this first)

1. Confirm the branch and that the work is still uncommitted: `git rev-parse --abbrev-ref HEAD` should say `feat/mavis-avatar`, and `git status --short` should list the files under "Current state" below.
2. No skill needs re-invoking. If you render pages, load `headless-chrome-verification` first.
3. Read this file. Trust it and `git status` over memory.
4. **Immediate next action:** ask the owner whether they accept the change (they were told to say "accept" after trying the local test copy). On yes: commit, then `deploy/deploy.sh`, then the owner makes a call from their phone. **Do not deploy before committing: the deploy script ships only what is committed at HEAD.**

## Current state (active files)

**Branch:** `feat/mavis-avatar`, 1 commit ahead of `origin/feat/mavis-avatar` (`54b92e05 docs: Johnny Reports handoff after deploy`, unpushed). All orb work is uncommitted on top of that.

**Files created (untracked):**
- `mavis/web/orb.js` — the orb. three.js core only, with its own glow and glitch passes. API: `createOrb(renderer)` gives `setSize`, `setState`, `setMood`, `update(dt, {voice, mic, spectrum})`, `render`, `boot`, `glitch`, `dispose`. Also exports `MOOD_NAMES` and `moodColor(name)`.
- `mavis/mood.py` — `mood_of(sentence)`: a word-list reader that returns `neutral`, `joy`, `anger`, `sadness`, `fear` or `disgust`. No model, no network.
- `mavis/tests/test_mood.py` — 23 tests for it.

**Files changed (uncommitted):**
- `mavis/web/call.js` — the orb is the default face; Keanu loads only with `?face=keanu`. Feeds the orb the voice level, the audio spectrum and the mic level. Mood, caption and the status label now follow the audio that is playing (see caveats).
- `mavis/web/call.html` — the model credit footer starts hidden and shows only with the model; the status label takes the mood colour.
- `mavis/call.py` — `CallDeps.mood` (optional). A caption message carries `"mood"` only when it is not neutral. A failing mood reader is logged and costs no sentence.
- `mavis/call_route.py` — serves `orb.js`; real calls use `mood.mood_of`.
- `mavis/tests/test_call.py`, `mavis/tests/test_call_route.py` — 8 new tests.

**Files later work will modify (untouched so far):**
- `mavis/avatar/tts.py` — if the owner picks a robot-filtered voice, the filter goes here (see "What's next").

**Scratch workspace / traps:**
- ⚠️ The test harness lives OUTSIDE the repo at `~/.mavis/orb-dev/` (copied from the session scratchpad, which will vanish). `orbsite/orb.js` and `orbsite/vendor` there are symlinks into this worktree, so the preview always shows the current `orb.js`.
- ⚠️ Two local servers were left running by the session and will be gone after a reboot: port 8765 (orb preview) and port 8770 (the real server with fake ears, brain and voice; key `secret123`). Restart commands are under "Verification idioms".
- ⚠️ The three "robot voice" samples in `~/.mavis/orb-dev/orbsite/*-2-ultron.wav` are demos only. Nothing in Johnny uses them.

**Not mine — leave alone:** `.DS_Store`; all Graywind trading code; `mavis/assets/voice/` and `assets/voice-kokoro/` (generated audio); the Keanu model and its code paths (kept on purpose, switchable).

## What has changed

- Orb built with three states told apart by motion: listening (rings fall inward when the caller talks), thinking (rings tilt into a spinning gyroscope, dust flattens into a disc), speaking (core ripples with the voice, a round spectrum, rings fly outward).
- Six moods set the colour and temperament: neutral cyan, joy yellow (bouncy, dust rises), anger red (spiky, trembles, glitches), sadness blue (dim, slow, dust falls like rain), fear purple (shrinks, jitters, light falters), disgust green (slow, lumpy). The owner asked for red and yellow; the other three were added by Claude and are easy to drop.
- Wired into the real call page. A full fake call through the real server in headless Chrome at phone size went: speaking/anger → speaking/joy → speaking/fear → listening, then idle/neutral after End. 60 fps on the Mac's GPU. No request for `model.glb`. Credit footer hidden.
- Test suite: **733 passed** (was 702).
- Voice decision recorded: the owner will not spend money on voice. The hired actor's cloned voice is parked (the 66 s sample and his consent are kept; never write his name). Three Kokoro voices with a metallic filter were rendered for the owner to pick from; no pick yet.

## What has failed / risks / caveats

- **Nothing has failed.**
- **UNVERIFIED:** a real phone (done criterion 1); timing with the real Kokoro voice (the test voice was instant); how it sounds (Claude cannot hear audio); whether the word-list reader picks sensible moods on Johnny's real answers. Expect it to stay neutral often.
- **One unexplained blank render.** One headless screenshot of the preview came out black once and never repeated. A guard was added for the likely cause (the page measured at zero size before layout), but the cause was not confirmed.
- **Decision that differs from what the owner was first told:** mood was going to be tagged by the AI brain. It is a word list instead, because that cannot change his answers or make him say a tag aloud. The owner was told.
- **The server announces ahead of the audio.** It sends every caption, and then `state: listening`, as soon as the audio is sent, not when it is heard. The page now attaches each caption and mood to its audio clip and shows them when that clip starts, and shows "speaking" while audio plays. `S.state` itself is unchanged, so the mic logic (`canListen`) behaves as before.
- **Colour no longer means state.** It used to (cyan/yellow/magenta). Now colour is mood and the states are motion only. Done criterion 2 depends on that being readable.
- **Animation work normally belongs in the claude.ai chat**, by the owner's rule of 10/27, because Claude Code's character animation was weak. The orb was built here at the owner's request and has no rig. Do not take it as licence to touch the Keanu rig.
- **Carried forward from the Reports handoff, not done this session:** check Johnny Reports done criterion 1 on Mon 11/16 and Tue 11/17 (both daily briefs arrive within ±5 min, at most 3 sentences, numbers match the dashboard).

## What's next (ordered)

1. Get the owner's accept. They can try it at `http://127.0.0.1:8770/johnny` with key `secret123` if that server is still up.
2. Commit the nine files above (not `.DS_Store`). Push only if the owner asks.
3. Deploy: `deploy/deploy.sh` from the repo root (host `johnny` over the tailnet). It ships committed files only.
4. Owner calls from their phone at `https://johnny.tail4beff0.ts.net/johnny`. Check the three done criteria. If it stutters, the page already drops to a lower resolution after 3 s under 20 fps; the next lever is fewer dust particles (`COUNT` in `orb.js`).
5. Ask the owner which robot voice they want (Onyx, George or Michael, with the filter) or none. If one: add the ffmpeg filter from `~/.mavis/orb-dev/ultron_demo.py` to the Kokoro path in `mavis/avatar/tts.py`, check the added delay per sentence, and regenerate the canned lines.
6. Check Johnny Reports done criterion 1 (see the Reports handoff).
7. Open question for the owner, not blocking: does he stay "Johnny" with the same attitude now that the face and voice are changing?

## Verification idioms used in this project (for the resuming session)

- **Tests:** `cd mavis && .venv/bin/python -m pytest -q` (expect 733 passed).
- **Syntax check of the page scripts:** `node --check mavis/web/orb.js && node --check mavis/web/call.js`.
- **Orb preview (no server code involved):** `cd ~/.mavis/orb-dev/orbsite && python3 -m http.server 8765 --bind 127.0.0.1`, then open `http://127.0.0.1:8765/index.html`. Useful query options: `?state=speaking&level=0.6&mood=anger` pins a state, level and mood; `&ff=6` skips the first six seconds for screenshots; `?voice=george` picks the sample for "Play voice".
- **Real server with fake ears, brain and voice:** `cd mavis && .venv/bin/python ~/.mavis/orb-dev/e2e/server.py "$PWD"` serves `http://127.0.0.1:8770/johnny`, key `secret123`. It writes only to a temp folder and calls nothing real. Every answer is the same three sentences (angry, happy, worried).
- **Scripted call in headless Chrome:** `cd ~/.mavis/orb-dev && OUT=/some/dir node probe_e2e.mjs` (needs the 8770 server). It prints the state/mood sequence and saves screenshots. `probe_gpu.mjs` and `probe.mjs` screenshot the preview; they take `OUT` and a `SHOTS` JSON list.
  - Trap: Chrome's fake microphone keeps sending frames, which interleave with frames injected through `__johnny.vad(...)` and stop an utterance from ever completing. The probe sets `__johnny.S.micNode.port.onmessage = null` first.
  - Trap: software rendering (`--use-angle=swiftshader`) runs the orb at under 10 fps. Use `--use-angle=metal` to measure frame rate.
- **Look at the screenshots yourself** before telling the owner anything renders correctly.
- **Debug hooks on the call page:** `window.__johnny` has `orb`, `mood`, `state`, `fps`, `live(on)`, `setState(s)`, `setMood(m)`, `vad(frame)`.
