# KIT-1 build plan

The order of work. Each ticket is one PR; its ID goes in the PR title (`M1-02: Whisper transcription`). Features (F-n) are defined in the [PRD](prd.md).

> **Status (2026-12-24):** stages 0 and 1 done apart from M1-06 (measure). Stage 2 built (M2-01 to M2-09); its measurement (M2-06's speech start over 20 questions) is still to do. Stage 3: done apart from M3-01 and M3-04 (they need Sam's desk photos). Stage 4: M4-01 to M4-04 done (tracking reworked after Sam's first desk test). M4-06: boxes steadied; tuning lost/found on Sam's desk and the app-side glide still to do. The interface redesign (M4-07 to M4-10) is merged, and the firefly logo is Kit's core and app icon. A Windows installer is built (`npm run tauri build`).

## Stage 0: Setup

M0-01 needs the Proxmox host or `sudo`, so Sam does it; Claude writes [new-kit-host.md](new-kit-host.md) (a how-to) alongside, and checks each result from inside the container.

| Ticket | Work | Done when |
|---|---|---|
| M0-01 | (Sam) NVIDIA driver (580 branch) on the Proxmox host; new LXC for Kit (Debian 13; size per the PRD default; nesting + keyctl); GPU shared in; Docker + NVIDIA container toolkit | `nvidia-smi` works inside a Docker container in the Kit LXC |
| M0-02 | Repo scaffolding: `server/` and `desktop/` skeletons, all checks, CI workflow, branch protection on `main` | An empty PR runs every check in CI and they pass |
| M0-03 | Claude API key and client token in the server's `.env`; check Sam's webcam: 10 photos of small parts from where it will be mounted, sent to Claude, read correctly? | A test call to Claude succeeds from the Kit container; a written verdict on the webcam (keep, or what to buy) |

## Stage 1: Ask by voice (F-1, F-7, F-11)

| Ticket | Work | Done when |
|---|---|---|
| M1-01 | Server: `/ask` endpoint with token auth, request checks and reason codes, as in [calling-kit.md](calling-kit.md) | Tests cover every reason code and a bad token |
| M1-02 | Server: Whisper transcription on the GPU | A test clip transcribes correctly; `no_speech` on silence |
| M1-03 | Server: Claude tool loop (no tools yet), system prompt ("How Kit should talk"), refusal handling, budget counter | Answers a text question; `budget_reached` when over the cap (tests use a fake Claude) |
| M1-04 | Server: storage module (SQLite) and history; `GET /history` | Every answered question is saved; search works; delete-all works |
| M1-05 | Desktop: full-screen Tauri app with push-to-talk hotkey, recording, transcript, answer view, history panel; style C minimal theme in one file | Sam asks "Kit, what's Ohm's law?" and gets an answer on Kit's monitor |
| M1-06 | Measure: 20 voice-only questions, record median time and cost in the README | Median under 4 seconds, or a note on what's slow |

## Stage 2: Camera, tabs and voice (F-2, F-3, F-5, F-8, F-9)

| Ticket | Work | Done when |
|---|---|---|
| M2-01 | Server: `vision` module (fit image for Claude, scale coordinates back), fully unit tested | Tests cover landscape, portrait, small and oversized images |
| M2-02 | Desktop: live video on Kit's monitor, camera picker, on/off toggle with indicator; the frame at hotkey release goes with the question | Video plays smoothly; the question frame reaches the server; nothing written to disk |
| M2-03 | Server: `open_tab` and `find_datasheet` tools, Anthropic web search tool | "What's this chip?" returns a datasheet link |
| M2-04 | Desktop: tab panel; `open_tab` action handler (https only) | Datasheet opens in a tab beside the camera view |
| M2-05 | Server: local voice model on the GPU (Kokoro, else Piper) behind `POST /speak` | Speech for a short answer in under 1.5 seconds |
| M2-06 | Desktop: speaks answers through the headset, mute toggle | Median speech start under 1.5 s after the text (20 questions) |
| M2-07 | Server: `safety` action and system prompt rules; safety test set and scoring script (runs only on request) | 9 of 10 risks flagged, no more than 2 false alarms |
| M2-08 | Desktop: safety callout, spoken first | Safety notes stand out and are heard before the answer |
| M2-09 | Server: `set_timer` and `cancel_timer` actions, running timers read from the request; desktop: keeps timers, sends them with each question, fires reminders through `/speak`, warns on close | "Remind me in 1 minute" speaks after a minute; "what timers are running?" lists it |

## Stage 3: Point at parts and notebook (F-4 pinned boxes, F-10)

| Ticket | Work | Done when |
|---|---|---|
| M3-01 | Box test set: 20+ desk photos with right answers marked, and a scoring script (runs only on request; costs money) | Script prints the hit rate and cost |
| M3-02 | Server: `highlight` tool, coordinates scaled back to the snapshot | Boxes come back in snapshot pixels |
| M3-03 | Desktop: labeled boxes drawn on the live video where Claude put them (pinned), cleared on the next question or dismissed | Boxes appear on the right parts while nothing moves |
| M3-04 | Measure against the test set; record the hit rate in the README | 80% or better, or open M4-05 |
| M3-05 | Server: project notebook tools (start/switch project, add note, search notes) on the storage module | "What did I wire to pin 4?" finds the note |
| M3-06 | Desktop: notes panel to list, edit and delete notes | Sam can fix a wrong note by hand |

## Stage 4: Boxes follow parts, and polish (F-4 tracking, F-6)

| Ticket | Work | Done when |
|---|---|---|
| M4-01 | Server: `/track` WebSocket with an OpenCV tracker; pick the tracker by testing on generated moving-image sequences (no recorded video) | Tests show boxes following a moving shape and reporting `lost` when it leaves |
| M4-02 | Desktop: stream frames to `/track` while boxes are shown; move boxes as updates arrive; fade with "lost track" | Sliding the breadboard moves the box with it |
| M4-03 | Follow-up questions within a session | "And the one next to it?" works |
| M4-04 | Settings screen: hotkey, camera, mute, speak the "why", effort, delete history | Every setting survives a restart |
| M4-05 | Only if M3-04 missed 80%: local detector on the Titan Xp to tighten boxes | Test set hit rate 80% or better |
| M4-06 | Make box tracking feel solid on Sam's desk. Sam, 2026-12-24: "definitely better than before but could still use some work. The boxes are constantly shaky". **Steady:** sub-pixel match peaks; angle held unless it really changes (hysteresis), so the box's size stops flickering; smoothing that's still quick when the part moves (e.g. a One Euro filter); an app-side glide matched to the update rate. **Lost less:** tune thresholds from the server's `box lost` / `box found again` logs on Sam's desk (numbers only, never images); add generated scenes for anything those logs show (focus hunting, glare, partly covered parts). Keep the rule: never box the wrong part | On a still board a box moves less than 1 px (generated scenes, measured); Sam says the boxes sit still and follow nudges, turns and shoves without LOST TRACK while the part is in view |
| M4-07 | Desktop: Ice + Amber theme (cyan for the app, amber for Kit, red for safety) and fonts, in the one theme file | Every text and background pair passes the contrast test; the app reads as the mockup |
| M4-08 | Desktop: windows Sam can drag, resize, snap, hide and maximize; taskbar; saved layouts (Ctrl+1/2/3); datasheet pages follow their window | Layouts survive a restart; the video window can't be closed |
| M4-09 | Desktop: the session as chat bubbles (Sam right, Kit left, safety first in its own bubble) | Follow-ups read back and forth; nothing is kept after the app closes |
| M4-10 | Desktop: Kit's core ring (idle, listening, thinking, speaking), the glowing edge while listening, the startup check, boxes that lock on | Each state is visible from the desk; motion stops under reduce-motion |

## Stage 5: Wake word and research board (proposed: waiting for Sam to approve the PRD change)

Nothing here is built until Sam approves F-12 and F-13. Tickets in order; the research board's first three card types come before the others.

| ID | Ticket | Done when |
|---|---|---|
| M5-01 | Train the "Hey Kit" model on the homelab GPU from computer-generated voices (no recordings of Sam); a script in the repo, the model file into the app | On generated test clips: hears the phrase, ignores near misses ("hey kid", "a kit") |
| M5-02 | Desktop: listen for "Hey Kit" in the app (on the PC only), end the question on silence, indicator, on/off toggle, paused while Kit speaks | The phrase starts listening like the hotkey; the toggle and indicator work; tests cover the state changes |
| M5-03 | (Sam) Measure the wake word: 10 tries at the desk, and false wakes over 4 hours of bench work | 9 of 10 heard and at most one false wake per 4 hours, or a note on what to tune |
| M5-04 | Server: datasheet fetcher (`https://` PDFs only, size cap, no home-network addresses), page text and page pictures, and a cache of the text | Tests with generated PDFs: finds the ratings and pin pages; refuses bad URLs; a cached part needs no download |
| M5-05 | Server: card tools for limits, pinout and datasheet page, values only from the fetched pages, each with its source and page; answers stream so cards arrive one at a time; the cost cap and 75% fallback | Tests with a fake Claude: cards stream in order, carry their sources, stop at the cap; the calling doc covers the streaming answer |
| M5-06 | Desktop: the research board: cards dock round the video's edges clear of the middle and the boxes, stream in, show sources, are numbered, highlight while spoken, and open, pin and dismiss by click | Tests cover docking, the 6-card limit, pinning and highlighting |
| M5-07 | Card commands by voice ("open card 2", "pin the pinout", "clear the board") without calling Claude | Each command works in under a second and costs nothing |
| M5-08 | (Sam and Claude) The check set: 10 common parts; check every number and pin, record speed and cost in the README | Every value matches the datasheet; average cost $0.15 or less |
| M5-09 | Later card types, one ticket each: warning (with F-8), wiring, code, image, then inventory (after the parts inventory) | Each card type has its own acceptance check |

## Stage 6: Later (needs a PRD change first)

A local model watching the video for risks between questions, local-only mode, parts inventory, seeing the PC screen, guided projects, notes into Obsidian.
