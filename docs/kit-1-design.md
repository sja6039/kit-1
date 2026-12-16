# KIT-1 design

Why Kit is built the way it is. For what it must do, see the [PRD](prd.md); for the order of work, the [build plan](build-plan.md).

> **Status (2026-12-16):** designed, not built. See the [README](../README.md#status-and-known-gaps).

## Core idea

The desktop app is a thin pair of eyes, ears and a screen. Everything that needs a GPU or a secret runs on the homelab server. The server's answer is **text plus a list of actions** (draw these boxes, open this link), so adding a new thing Kit can do means adding one tool on the server and, if it shows something, one action handler in the app.

## Request flow

```mermaid
sequenceDiagram
    participant App as Desktop app
    participant API as server: api
    participant Speech as server: speech
    participant Vision as server: vision
    participant Loop as server: assistant
    participant Claude as Claude API
    App->>API: POST /ask (audio, snapshot, session_id)
    API->>Speech: transcribe(audio)
    Speech-->>API: transcript
    API->>Vision: fit_for_claude(snapshot)
    Vision-->>API: resized image + scale
    API->>Loop: ask(transcript, image, session)
    loop until Claude stops calling tools
        Loop->>Claude: messages + tools
        Claude-->>Loop: tool calls or final answer
        Loop->>Loop: run tools, collect actions
    end
    Loop-->>API: text + actions (box coords in resized frame)
    API->>Vision: scale boxes to the original snapshot
    API-->>App: { answered, transcript, text, actions }
```

## Tech stack

| Area | Choice |
|---|---|
| Server language | Python 3.12, managed with `uv` |
| Server HTTP | FastAPI + Uvicorn |
| Claude | Official `anthropic` Python SDK, model `claude-opus-5-5` |
| Speech to text | `faster-whisper` on CUDA 12 |
| Images | Pillow |
| Server checks | `ruff` (format and lint), `pyright` (strict types), `pytest` |
| Desktop | Tauri 2, TypeScript (strict), React, Vite |
| Desktop checks | `tsc`, `eslint`, `prettier`, `vitest`; `cargo fmt`, `cargo clippy` for the small Rust part |
| Server runtime | Docker container in its own LXC on the homelab, GPU shared in |

Every library beyond these needs a dated Decision below.

## Decisions

### Decision: desktop app only, no phone (2026-12-16)

Kit is for working at the desk, where both hands are busy and the camera can see the bench.

- Trade-off: no answers away from the desk.
- Set aside: an installable web app for the phone. It would need remote access (Tailscale) and a second UI.
- To undo: add a web client that calls the same `/ask` API; the server doesn't change.

### Decision: Tauri for the desktop app (2026-12-16)

Tauri gives a global hotkey, an always-on-top window and camera access through the webview, with a small install on Windows.

- Trade-off: a small Rust layer to maintain.
- Set aside: Electron (heavier, larger install); a browser page (no global hotkey, so you'd have to click it first).
- To undo: the UI is plain React; it moves to Electron with only the hotkey and window code rewritten.

### Decision: thin app, server does the work (2026-12-16)

The GPU and the API key are on the homelab, so the work happens there.

- Trade-off: Kit doesn't work when the homelab is down.
- Set aside: running Whisper and calling Claude from the desktop. That puts the API key on the desktop and needs a GPU there.

### Decision: Python + FastAPI for the server (2026-12-16)

Whisper, detection models and the Anthropic SDK are all first-class in Python.

- Trade-off: more dependencies than a single-binary server.
- Set aside: Go (Jupiter's stack): it has an Anthropic SDK, but no good local Whisper or detection libraries.

### Decision: Claude Opus 5.5 at low effort (2026-12-16)

Opus 5.5 is the current default Claude model, with strong vision, at $4 / $20 per million input/output tokens. Low effort keeps answers quick for a conversation.

- Trade-off: about $0.04–0.05 per question with a full-size snapshot, about $0.01 without.
- Set aside: Claude Haiku 5.5 (much cheaper; weaker vision; worth measuring against Opus on the box test set later).
- To undo: `KIT_CLAUDE_MODEL` and `KIT_CLAUDE_EFFORT` in `.env`.

### Decision: our own tool loop on the Messages API (2026-12-16)

Kit's loop is short, needs a fast reply and runs tools on the homelab and the desktop, so the server runs the loop itself.

- Trade-off: we write and test the loop (a few dozen lines).
- Set aside: Anthropic's Managed Agents, which host the loop and a sandbox for you. That adds a hosted session per question and runtime billing, for tools that must run on our machines anyway.

### Decision: Claude draws the boxes; a local detector only if needed (2026-12-16)

Claude can return bounding boxes as pixel coordinates on the image it was sent. That's the simplest path to F-4.

- Trade-off: boxes may be loose on tiny parts.
- Set aside for now: a local open-vocabulary detector on the Titan Xp (Grounding DINO, OWLv2, YOLO-World or Florence-2) to tighten each box. Built in stage 4 only if the box test set misses its 80% target.

### Decision: resize before sending, scale boxes back (2026-12-16)

Claude processes images up to 2576 px on the long edge and 4784 visual tokens; anything larger is resized silently, which shifts every coordinate it returns. So the server resizes to the exact size Claude will use, asks for absolute pixel coordinates (Claude is worse at 0–1000 normalized ones), then scales boxes back to the original snapshot.

- Trade-off: the server owns some image math, which needs tests.
- To undo: none needed; this is required for correct boxes.

### Decision: a shared token between app and server (2026-12-16)

The server spends money on every question, so only Kit's own app may call it, even on the home network.

- Trade-off: one more secret to set on both machines.
- Set aside: no auth (any device on the network could run up the bill); full user accounts (only one user).

### Decision: "Hey Kit" as the future wake phrase (2026-12-16)

Single-syllable wake words trigger falsely and get missed. The hotkey stays the main way to talk to Kit.

### Decision: feature branches into main; Sam merges (2026-12-16)

There's no separate production environment yet, so one reviewed PR per ticket into `main` is enough.

- Trade-off: no staging step before `main`.
- Set aside: Jupiter's feature → dev → main flow, until there's a deployed server worth protecting.
- To undo: create `dev` from `main` and point feature PRs at it.

## Gotchas

- **Pascal GPU:** stay on the 580 NVIDIA driver branch and CUDA 12 builds. CUDA 13 and libraries like vLLM don't support it.
- **Camera placement matters more than resolution:** overhead, looking straight down, with even light. An angled monitor webcam can't read resistor bands.
- **Claude refusals:** a response can end with `stop_reason: "refusal"`. Kit turns this into the `claude_refused` reason and has the server-side fallback turned on.

## Open items

See [Open questions and their defaults](prd.md#open-questions-and-their-defaults) in the PRD.
