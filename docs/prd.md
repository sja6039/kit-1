# KIT-1 product requirements

What Kit must do, what it won't, and the rules for building it without stopping to ask at every step.

> **Status (2026-12-24):** agreed with Sam, including his answers on interface, hardware, abilities, live video and look; the look and the main screen changed on 2026-12-24 (Interface, below). Day-to-day status lives in the [README](../README.md#status-and-known-gaps).

## Goal

When Sam is working at the electronics desk, he can ask a question out loud and get a useful answer in a few seconds, without putting down what he's holding. Kit can see the desk, point at parts, pull up the right documents, and teach as it goes: electronics is a new hobby for Sam.

## Who uses it

One person, Sam, at one desk, on one Windows PC, wearing a headset. He's new to electronics and wants to learn all of it: microcontrollers, soldering and surface-mount parts, and more. The server runs on his homelab. There are no other users, accounts or sign-ups.

## How Kit should talk

**A terse expert who teaches.** Lead with the shortest useful answer, then one or two lines of why, so Sam learns the reason:

> Top left, boxed. That's 10 kΩ.
> Why: brown (1), black (0), orange (×1,000) = 10,000 Ω. Gold band = ±5%.

No small talk or filler. Explain jargon the first time it comes up in a session. **Safety comes first:** when Kit notices a risk, it says so even when not asked (see F-8).

## Non-goals

These are out of scope. Don't build them unless this doc changes.

- A phone app or any access from outside the home network
- Multiple users, accounts or sharing
- Controlling the PC: Kit never opens local files, runs programs or types into other apps
- Storing camera images or audio, anywhere. (Text history and notes are stored on the homelab only: see F-10, F-11.)
- Seeing the PC screen (possible later; needs a PRD change)
- Claude watching the video continuously. It looks only at the frame from the moment Sam asks; about $0.04 a frame makes watching cost roughly $140 an hour. (A local model watching for risks between questions is a possible later feature.)
- Training or fine-tuning models

## Interface

- **Kit gets its own monitor, full screen**: live video, boxes, answer and tabs are always visible, like a bench instrument.
- **Live video, always on:** the camera feed plays continuously, and highlight boxes sit on the live video, following parts as they move.
- **Hold to talk:** hold the hotkey while speaking, release to send.
- **Look (changed 2026-12-24, agreed with Sam):** the bench instrument style evolved toward a minimal HUD, "Ice + Amber": a blue-black background, ice cyan for the app itself (windows, controls, timers, Kit's core), amber only for Kit's words and the boxes it draws, red only for safety. Monospace readouts and a squared display face for the wordmark and big numbers; still little chrome, and the video is always on screen and the biggest window by default. Colors and type live in one theme file.
- **A desktop of windows (2026-12-24):** the main screen is a set of windows (video, chat, docs, notes, history, timers) that Sam can drag, resize, snap to the screen's halves, hide and bring back, with saved layouts. The video window can't be closed. Kit's answers read as chat bubbles, back and forth.

## Features

Each feature has an ID that tickets in the [build plan](build-plan.md) refer to. A feature is done when every acceptance criterion holds.

### F-1 Ask by voice

Hold a hotkey, speak, release; the answer appears on Kit's monitor.

- Holding the hotkey records from the headset microphone; releasing sends it. It works while another app has focus.
- The screen shows what Kit heard (the transcript) above the answer.
- With nothing said, the screen shows the `no_speech` message from the server, not an error.
- Median time from releasing the hotkey to the answer text is under **4 seconds** for a voice-only question (measured over 20 questions).

### F-2 Live video and showing Kit the desk

The desk is always on screen as live video, and Kit looks at it when you ask.

- When the camera is on, its live video fills the main area of Kit's monitor at the camera's full frame rate, with no visible delay.
- The frame at the moment you release the hotkey is sent with the question. Only that one frame goes to Claude.
- A visible indicator shows whenever the camera is on, and a camera toggle turns it off.
- Video and frames exist only in memory. Nothing is written to disk on either machine.
- Kit answers questions about what's in view: it can name a common component, read a part marking that's legible in the snapshot, and read resistor color bands in good light.

### F-3 Open docs and links

Kit opens useful pages beside the camera view.

- Pages Kit opens appear as tabs in a side panel.
- Only `https://` URLs open. Anything else is refused by the server and the app.
- Asking "what's this chip?" with a legible marking in view gives the part name and opens a datasheet for it.

### F-4 Point at parts on live video

Kit draws boxes around what it's talking about, on the live video.

- Boxes and short labels appear on the live video, over the parts Kit means.
- When a part moves (the board slides, the camera bumps), its box follows it.
- If a part leaves the frame or is covered, its box fades out with a short "lost track" note, rather than pointing at the wrong place.
- Boxes clear when the next question starts, or when Sam dismisses them.
- On the box test set (at least 20 desk photos with the right answer marked by hand), the box contains the right part for at least **80%** of questions.

### F-5 Spoken replies

Kit says its answer through the headset, in a voice generated on the homelab.

- Kit speaks the short answer; the "why" lines are spoken too unless Sam turns that off.
- A mute toggle on screen; muted, Kit only shows text.
- Speech starts within **1.5 seconds** of the answer text appearing (median over 20 questions).

### F-6 Follow-up questions

Within one app session, Kit remembers earlier questions, so "and the one next to it?" works. Restarting the app starts fresh.

### F-7 Stay in budget

- The server counts Claude API spend from each response's token usage.
- When this month's spend reaches the cap (`KIT_MONTHLY_BUDGET_USD`, default **20**), the server answers with the `budget_reached` reason instead of calling Claude.

### F-8 Safety first

Kit flags risks it notices, even when the question was about something else.

- Covers at least: mains voltage, lithium batteries (puffed, damaged or shorted), an LED without a series resistor, reversed polarity on electrolytic capacitors, and soldering safety (fumes, hot iron).
- A safety note shows as a distinct callout on screen and is spoken first.
- On the safety test set (at least 10 desk photos or questions with a known risk, and 10 without), Kit flags at least **9 of 10** risks and raises no more than **2** false alarms.

### F-9 Timers and reminders

- "Kit, remind me in 10 minutes to check the glue" sets a timer; "at 6 pm" works too.
- When it fires, Kit says the reminder through the headset and shows it on screen.
- Timers live in the desktop app. If the app is closed, they're lost, and the app says so when it closes with timers running.
- "Kit, what timers are running?" and "cancel the glue timer" work.

### F-10 Project notebook

Kit keeps notes per project.

- "Kit, start a project called LED cube" sets the current project; "switch to …" changes it.
- "Kit, note that pin 4 is TX" saves a note to the current project.
- "What did I wire to pin 4?" finds it, and Kit says which project and when it was noted.
- Notes are text only, stored on the homelab server, and never in Git.
- Sam can list, edit and delete notes in the app.

### F-11 History

- Every question and answer (text only) is saved on the homelab server.
- A history panel lists past questions, newest first, with search.
- "Delete all history" in settings removes it; there's no other expiry.

### Later

Sam wants Kit to keep growing. Ideas to consider after these features (each needs a PRD change): a parts inventory, seeing the PC screen, guided step-by-step projects, writing notes into Obsidian, and a local model that watches the video for risks between questions.

## Constraints

| Area | Constraint |
|---|---|
| Desktop | Windows 10/11 only; Kit runs full screen on its own monitor |
| Audio | Headset mic in, headset out |
| Camera | Sam's existing webcam to start; checked for reading small parts in M0-03 |
| GPU | Titan Xp (Pascal, 12 GB): CUDA 12 builds; nothing that needs a newer GPU |
| Homelab | Kit container: 8 GB RAM plus 2 GB swap, 4 cores (the host has about 15.5 GB free; set 2026-12-16) |
| Network | Server listens on the home network only; every request needs the shared client token |
| Secrets | The Claude API key and client token live in `.env` on the server (and the token on the desktop); never in Git, logs or docs |
| Spend | Development and testing stay under **$20 / month** of Claude API use |
| Privacy | Live video goes no further than the homelab (only while boxes are being tracked). One frame and the audio go to the Claude API only when Sam asks a question. Nothing visual or audio is ever stored. Text history and notes stay on the homelab. |

## Working on this without asking

This section lets Claude build Kit ticket by ticket without checking in at every step.

### Decide alone

- Anything inside this PRD, the design decisions and the approved stack (see [design](kit-1-design.md#tech-stack))
- Code structure, names, tests, UI layout details, error wording, the wording of Kit's system prompt (within "How Kit should talk")
- Small, well-maintained libraries within the stack's own ecosystem, when they replace meaningful work. Add a dated Decision to the design doc.
- The order of tickets within a stage
- Defaults for the open questions below

### Always ask Sam first

- Anything that costs money other than Claude API use within the budget
- Going over the **$20 / month** API budget, or a single test run likely to cost over **$5**
- Changing this PRD: goals, non-goals, features or acceptance criteria
- Storing or sending camera, audio, history or note data anywhere the PRD doesn't say
- Exposing the server beyond the home network
- Changing repo settings, visibility or the license
- Anything on the Proxmox host or that needs `sudo`

### Stop and ask when

- An acceptance criterion can't be met as written
- Two docs disagree and the order below doesn't settle it

When docs disagree: the newest dated **Decision** in [kit-1-design.md](kit-1-design.md) wins, then this PRD, then the build plan.

### How work flows

- One ticket per PR, branched from `main`. Claude opens the PR and does **not** merge it; Sam reviews and merges in batches.
- While a PR waits, Claude moves to the next ticket that doesn't depend on it. If every remaining ticket depends on unmerged work, Claude stops and says so.

## Definition of done (every ticket)

- The ticket's acceptance criteria hold.
- All checks pass locally and in CI (see [contributing](contributing.md#checks-before-every-pr)).
- Tests for new behaviour sit with the code, and pass without network access or a GPU.
- Docs changed in the same PR: README status table, the calling doc for any API change, and a dated Decision for any significant choice.
- The PR body follows the template (Summary, Docs, For review, Test plan).
- No secrets, images, audio, history or notes in the diff.

## Open questions and their defaults

Build with the default; Sam can change it later.

| Question | Default |
|---|---|
| Push-to-talk hotkey | `Ctrl+Shift+Space`, changeable in settings |
| Open docs in-app or in the normal browser? | In-app tabs |
| Click before a tab opens? | No (`https://` only is the safety rule) |
| Snapshot size sent to Claude | Largest size Claude processes without resizing (2576 px long edge); revisit after measuring cost |
| Claude effort level | `low`; raise per question type if answers are weak |
| Voice for spoken replies | A clear English voice from the local voice model; Sam chooses when F-5 lands |
| Kit container size | 8 GB RAM + 2 GB swap, 4 cores, 50 GB disk (Sam, 2026-12-16) |
