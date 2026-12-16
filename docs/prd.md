# KIT-1 product requirements

What Kit must do, what it won't, and the rules for building it without stopping to ask at every step.

> **Status (2026-12-16):** agreed with Sam. Day-to-day status lives in the [README](../README.md#status-and-known-gaps).

## Goal

When Sam is working at the electronics desk, he can ask a question out loud and get a useful answer in a few seconds, without putting down what he's holding. Kit can see the desk, point at parts and pull up the right documents.

## Who uses it

One person, Sam, at one desk, on one Windows PC. The server runs on his homelab. There are no other users, accounts or sign-ups.

## Non-goals

These are out of scope. Don't build them unless this doc changes.

- A phone app or any access from outside the home network
- Multiple users, accounts or sharing
- Controlling the PC: Kit never opens local files, runs programs or types into other apps
- Recording or storing camera images, audio or transcripts
- Live video understanding (boxes that follow parts) before stage 5
- Training or fine-tuning models

## Features

Each feature has an ID that tickets in the [build plan](build-plan.md) refer to. A feature is done when every acceptance criterion holds.

### F-1 Ask by voice

Hold a hotkey, speak, release; the answer appears as text.

- Holding the hotkey records from the default microphone; releasing sends it. It works while another app has focus.
- The app shows what Kit heard (the transcript) above the answer.
- With nothing said, the app shows the `no_speech` message from the server, not an error.
- Median time from releasing the hotkey to the answer is under **4 seconds** for a voice-only question (measured over 20 questions).

### F-2 Show Kit the desk

Kit sees the desk when you ask.

- A camera toggle in the app; when on, a frame from the chosen camera is taken at the moment you release the hotkey and sent with the question.
- A visible indicator shows whenever the camera is on.
- Snapshots exist only in memory for that one question. Nothing is written to disk on either machine.
- Kit answers questions about what's in view: it can name a common component, read a part marking that's legible in the snapshot, and read resistor color bands in good light.

### F-3 Open docs and links

Kit opens useful pages beside the camera view.

- Pages Kit opens appear as tabs in a side panel of the app.
- Only `https://` URLs open. Anything else is refused by the server and the app.
- Asking "what's this chip?" with a legible marking in view gives the part name and opens a datasheet for it.

### F-4 Point at parts

Kit draws boxes around what it's talking about.

- Boxes and short labels appear on a frozen copy of the snapshot the question was asked with.
- Boxes clear when the next question starts.
- On the box test set (stage 3: at least 20 desk photos with the right answer marked by hand), the box contains the right part for at least **80%** of questions.

### F-5 Spoken replies

Kit says its answer out loud, using a voice generated on the homelab. Can be muted from the app.

### F-6 Follow-up questions

Within one app session, Kit remembers earlier questions, so "and the one next to it?" works. Restarting the app starts fresh.

### F-7 Stay in budget

- The server counts Claude API spend from each response's token usage.
- When this month's spend reaches the cap (`KIT_MONTHLY_BUDGET_USD`, default **20**), the server answers with the `budget_reached` reason instead of calling Claude.

## Constraints

| Area | Constraint |
|---|---|
| Desktop | Windows 10/11 only |
| GPU | Titan Xp (Pascal, 12 GB): CUDA 12 builds; nothing that needs a newer GPU |
| Network | Server listens on the home network only; every request needs the shared client token |
| Secrets | The Claude API key and client token live in `.env` on the server (and the token on the desktop); never in Git, logs or docs |
| Spend | Development and testing stay under **$20 / month** of Claude API use |
| Privacy | Images and audio are sent to the Claude API only when Sam asks a question; nothing is stored |

## Working on this without asking

This section lets Claude build Kit ticket by ticket without checking in at every step.

### Decide alone

- Anything inside this PRD, the design decisions and the approved stack (see [design](kit-1-design.md#tech-stack))
- Code structure, names, tests, UI layout details, error wording
- Small, well-maintained libraries within the stack's own ecosystem, when they replace meaningful work. Add a dated Decision to the design doc.
- The order of tickets within a stage
- Defaults for the open questions below

### Always ask Sam first

- Anything that costs money other than Claude API use within the budget
- Going over the **$20 / month** API budget, or a single test run likely to cost over **$5**
- Changing this PRD: goals, non-goals, features or acceptance criteria
- Storing or sending camera, audio or transcript data anywhere the PRD doesn't say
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
- No secrets, images, audio or transcripts in the diff.

## Open questions and their defaults

Build with the default; Sam can change it later.

| Question | Default |
|---|---|
| Push-to-talk hotkey | `Ctrl+Shift+Space`, changeable in settings |
| Open docs in-app or in the normal browser? | In-app tabs |
| Click before a tab opens? | No (`https://` only is the safety rule) |
| Snapshot size sent to Claude | Largest size Claude processes without resizing (2576 px long edge); revisit after measuring cost |
| Claude effort level | `low`; raise per question type if answers are weak |
| Voice for spoken replies | Pick a clear English voice; Sam chooses in stage 4 |
