# KIT-1 build plan

The order of work. Each ticket is one PR; its ID goes in the PR title (`M1-02: Whisper transcription`). Features (F-n) are defined in the [PRD](prd.md).

> **Status (2026-12-16):** no tickets started. Stage 0 needs Sam at the Proxmox host.

## Stage 0: Homelab setup (Sam)

These need the Proxmox host or `sudo`, so Sam does them. Claude writes `docs/new-kit-host.md` (a how-to) alongside, and checks each result from inside the container.

| Ticket | Work | Done when |
|---|---|---|
| M0-01 | NVIDIA driver (580 branch) on the Proxmox host; new LXC for Kit (Debian 13, 4 cores, 16 GB RAM, 50 GB disk, nesting + keyctl); GPU shared in; Docker + NVIDIA container toolkit | `nvidia-smi` works inside a Docker container in the Kit LXC |
| M0-02 | Repo scaffolding: `server/` and `desktop/` skeletons, all checks, CI workflow, branch protection on `main` | An empty PR runs every check in CI and they pass |
| M0-03 | Claude API key and client token in the server's `.env`; overhead webcam mounted | A one-off test call to Claude succeeds from the Kit container |

## Stage 1: Ask by voice (F-1, F-7)

| Ticket | Work | Done when |
|---|---|---|
| M1-01 | Server: `/ask` endpoint with token auth, request checks and reason codes, as in [calling-kit.md](calling-kit.md) | Tests cover every reason code and a bad token |
| M1-02 | Server: Whisper transcription on the GPU | A test clip transcribes correctly; `no_speech` on silence |
| M1-03 | Server: Claude tool loop (no tools yet), system prompt, refusal handling, budget counter | Answers a text question; `budget_reached` when over the cap (tests use a fake Claude) |
| M1-04 | Desktop: Tauri app with push-to-talk hotkey, recording, transcript and answer view | Sam asks "Kit, what's Ohm's law?" and gets an answer |
| M1-05 | Measure: 20 voice-only questions, record median time and cost in the README | Median under 4 seconds, or a note on what's slow |

## Stage 2: Camera and tabs (F-2, F-3)

| Ticket | Work | Done when |
|---|---|---|
| M2-01 | Server: `vision` module (fit image for Claude, scale coordinates back), fully unit tested | Tests cover landscape, portrait, small and oversized images |
| M2-02 | Desktop: camera picker, on/off toggle with indicator, snapshot on hotkey release | Snapshot reaches the server; nothing written to disk |
| M2-03 | Server: `open_tab` and `find_datasheet` tools, Anthropic web search tool | "What's this chip?" returns a datasheet link |
| M2-04 | Desktop: tab panel; `open_tab` action handler (https only) | Datasheet opens in a tab beside the camera view |

## Stage 3: Point at parts (F-4)

| Ticket | Work | Done when |
|---|---|---|
| M3-01 | Box test set: 20+ desk photos with right answers marked, and a script that scores Kit against them (runs only on request; costs money) | Script prints the hit rate and cost |
| M3-02 | Server: `highlight` tool, coordinates scaled back to the snapshot | Boxes come back in snapshot pixels |
| M3-03 | Desktop: frozen snapshot view with labeled boxes, cleared on the next question | Boxes appear on the right parts |
| M3-04 | Measure against the test set; record the hit rate in the README | 80% or better, or open a stage 4 ticket for the local detector |

## Stage 4: Voice and polish (F-5, F-6)

| Ticket | Work |
|---|---|
| M4-01 | Spoken replies with a local voice model on the homelab; mute toggle |
| M4-02 | Follow-up questions within a session |
| M4-03 | Settings screen: hotkey, camera, mute, effort |
| M4-04 | Only if M3-04 missed 80%: local detector on the Titan Xp to tighten boxes |

## Stage 5: Later (needs a PRD change first)

Live overlay that follows parts, "Hey Kit" wake word, local-only mode.
