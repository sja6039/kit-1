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
| Server language | Python 3.13 (3.12 to 3.14 supported), managed with `uv` |
| Server HTTP | FastAPI + Uvicorn |
| Claude | Official `anthropic` Python SDK, model `claude-opus-5-5` |
| Speech to text | `faster-whisper` on CUDA 12 |
| Images | Pillow |
| Text to speech | Kokoro (`kokoro-onnx`, int8 model) with the Heart voice, on the server's CPU; Piper voices still selectable. See the 2026-12-24 Decision |
| History and notes | SQLite through Python's built-in `sqlite3`, in the server's data folder |
| Box tracking | OpenCV template matching (`opencv-python-headless`) on the server: each part's snapshot, searched for near where it's expected and at a few angles; see the 2026-12-24 Decisions |
| Server checks | `ruff` (format and lint), `pyright` (strict types), `pytest` |
| Desktop | Tauri 2, TypeScript (strict), React, Vite |
| Desktop checks | `tsc`, `eslint` (with `typescript-eslint` strict type-checked rules), `prettier`, `vitest`; `cargo fmt`, `cargo clippy` for the small Rust part |
| Package managers | `uv` (server), `npm` (desktop), `cargo` (Rust) |
| Server runtime | Docker container in its own LXC on the homelab, GPU shared in |

Every library beyond these needs a dated Decision below.

## Decisions

Decisions are listed by topic, not date. All of the first set were made with Sam on 2026-12-16.

### Decision: desktop app only, no phone (2026-12-16)

Kit is for working at the desk, where both hands are busy and the camera can see the bench.

- Trade-off: no answers away from the desk.
- Set aside: an installable web app for the phone. It would need remote access (Tailscale) and a second UI.
- To undo: add a web client that calls the same `/ask` API; the server doesn't change.

### Decision: Kit gets its own monitor, full screen (2026-12-16)

Sam's hands are on the work, so Kit's view should always be there without switching windows, like a bench instrument.

- Trade-off: needs a spare monitor; the layout is designed for a landscape screen, not a small window.
- Set aside: an always-on-top side panel and a pop-up window. Both cover other work and hide the camera view.
- To undo: the layout is fluid; run the app windowed.

### Decision: headset for audio (2026-12-16)

A headset mic hears Sam clearly over fans and fume extractors, which matters most for part numbers, and Kit's spoken replies go only to him.

- Trade-off: Sam wears a headset at the desk.
- Set aside: a desk mic (picks up tool noise) and the webcam mic (too far away when mounted overhead).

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

### Decision: the desktop app can't open files or programs, by construction (2026-12-16)

Tauri's starter app includes the "opener" plugin, which lets the web app open files, folders and programs on the PC. Kit must never do that (PRD non-goal), so the plugin is removed, the app's permissions are only Tauri's core set, and its content security policy allows only the app's own files. Tickets that connect to the Kit server (M1-05) or show camera video (M2-02) widen the policy by exactly what they need, each with a dated Decision.

- Trade-off: every new kind of connection needs a deliberate policy change.
- Set aside: Tauri's default of no policy at all.
- To undo: not advised; this is the safety rule in code.

### Decision: Rust checks run on Windows in CI (2026-12-16)

`cargo clippy` compiles the Tauri app, which on Linux needs WebKitGTK system libraries. Kit only ships on Windows, so CI runs the Rust job on Windows, where Tauri needs nothing extra.

- Trade-off: the Windows job is the slowest check (a few minutes, less with its cache).
- Set aside: installing WebKitGTK on Linux runners and dev machines just to lint.

### Decision: Claude Opus 5.5 at low effort (2026-12-16)

Opus 5.5 is the current default Claude model, with strong vision, at $4 / $20 per million input/output tokens. Low effort keeps answers quick for a conversation.

- Trade-off: about $0.02 to $0.03 per question with a camera frame (a frame is at most 4,784 input tokens, about $0.02; a 1080p frame is 2,691, about $0.01), about $0.01 without.
- Set aside: Claude Haiku 5.5 (much cheaper; weaker vision; worth measuring against Opus on the box test set later).
- To undo: `KIT_CLAUDE_MODEL` and `KIT_CLAUDE_EFFORT` in `.env`.

### Decision: our own tool loop on the Messages API (2026-12-16)

Kit's loop is short, needs a fast reply and runs tools on the homelab and the desktop, so the server runs the loop itself.

- Trade-off: we write and test the loop (a few dozen lines).
- Set aside: Anthropic's Managed Agents, which host the loop and a sandbox for you. That adds a hosted session per question and runtime billing, for tools that must run on our machines anyway.

### Decision: live video on screen; Claude sees one frame per question (2026-12-16)

Sam wants a live view of the desk, not snapshots. Showing video is free and local, but Claude reading video is not: at about $0.04 a frame, watching at one frame a second would cost roughly $140 an hour. So the app shows live video all the time, and sends Claude only the frame from the moment the hotkey is released.

- Trade-off: Kit knows nothing about what happens between questions.
- Set aside: Claude watching continuously (cost); a local vision model watching for risks (possible later on the Titan Xp, but a project of its own).
- To undo: nothing to undo; any future watcher adds to this.

### Decision: a local tracker keeps boxes on moving parts (2026-12-16)

Claude finds a part once; then an OpenCV tracker on the server follows that patch of the image from frame to frame, at video speed and at no API cost. While boxes are on screen, the app streams frames (reduced to about 720p, 15 per second) to the server over a WebSocket, and the server streams back where each box is now. When the tracker loses a part, its box fades with "lost track".

- Trade-off: boxes trail the video by roughly a tenth of a second on the home network; video leaves the PC (to the homelab only) while boxes are shown.
- Set aside: tracking inside the app (no mature tracker for TypeScript or the webview; OpenCV through Rust is painful to build on Windows); asking Claude again on every move (cost and delay).
- To undo: boxes stay pinned where Claude put them (stage 3 behaviour); the `/track` connection simply isn't opened.

### Decision: style C (bench instrument), kept minimal (2026-12-16)

> Replaced on 2026-12-24 by "Ice + Amber" (below).

Sam picked the bench instrument look and asked to keep it minimal: dark graphite, an amber accent, monospace readouts, one slim status line instead of readout tiles, and the live video taking most of the screen. All colors and type live in one theme file.

- Set aside: the sci-fi HUD (A) and the light, clean style (B); both stay on the look options page.

### Decision: Claude draws the boxes; a local detector only if needed (2026-12-16)

Claude can return bounding boxes as pixel coordinates on the image it was sent. That's the simplest path to F-4.

- Trade-off: boxes may be loose on tiny parts.
- Set aside for now: a local open-vocabulary detector on the Titan Xp (Grounding DINO, OWLv2, YOLO-World or Florence-2) to tighten each box. Built in stage 4 only if the box test set misses its 80% target.

### Decision: resize before sending, scale boxes back (2026-12-16)

Claude processes images up to 2576 px on the long edge and 4784 visual tokens; anything larger is resized silently, which shifts every coordinate it returns. So the server resizes to the exact size Claude will use, asks for absolute pixel coordinates (Claude is worse at 0–1000 normalized ones), then scales boxes back to the original snapshot.

- Trade-off: the server owns some image math, which needs tests.
- To undo: none needed; this is required for correct boxes.

### Decision: how frames are fitted for Claude (2026-12-17)

`vision/sizing.py` is a port of the sizing function in Anthropic's "Image coordinates and resizing" guide (checked 2026-12-17), tested against the guide's own worked examples. Frames that already fit are sent at their own size: a 1080p frame (2,691 tokens) and even a 1440p frame (exactly 4,784) go whole; a 4K frame becomes 2576x1449. Frames are re-encoded as JPEG at quality 90, upright (a camera's rotation tag is applied), in memory only. Each image block carries `oversized_image: "error"`, so if our sizing and the API's ever disagree, the request fails instead of every box drifting.

- Trade-off: a 4K camera gains nothing over 1440p, since both end up at the token limit; pick the camera's resolution accordingly.
- Set aside: letting the API resize (silent coordinate shifts); PNG (several times larger, no visible gain).

### Decision: a shared token between app and server (2026-12-16)

The server spends money on every question, so only Kit's own app may call it, even on the home network.

- Trade-off: one more secret to set on both machines.
- Set aside: no auth (any device on the network could run up the bill); full user accounts (only one user).

### Decision: `/ask` checks the token before reading anything, and keeps uploads in memory (2026-12-16)

FastAPI normally parses form fields before running auth, and Starlette writes uploads over 1 MB to a temporary file. Together, that would let a caller without the token make Kit read and parse uploads, and would put audio and camera frames on disk, which the PRD forbids. So `/ask` takes the raw request: the token check runs first, then the body is read into memory with a cap of about 12 MB and parsed without ever spilling to disk. Tests check both.

- Trade-off: about 25 lines of our own form handling instead of FastAPI's form parameters, and up to 12 MB of memory per request in flight (fine for one user).
- Set aside: FastAPI form parameters (the two problems above); a reverse proxy to enforce size limits (another moving part for one user).

### Decision: the client token is at least 32 characters (2026-12-16)

The server refuses to start with a missing or short `KIT_CLIENT_TOKEN`, and its error says how to make a good one. That stops a placeholder like `changeme` from guarding the API budget. Comparison is constant-time, and the settings object never prints the token.

- Trade-off: none worth noting; the generated token is 43 characters.

### Decision: refusal fallbacks on, at Anthropic's recommended model (2026-12-16)

Opus 5.5 can decline a question on policy grounds (for example cybersecurity). Kit's questions are electronics, so this should be rare, but a hobbyist asking about, say, a microcontroller's debug port could trip it. Every request sends `fallbacks: "default"` (beta `server-side-fallback-2026-07-01`): on a decline, the API re-runs the question on the model Anthropic recommends for that kind of decline, in the same call. Only if every model declines does Kit answer `claude_refused`.

- Trade-off: a fallback answer comes from a different model (Claude Opus 5 or 4.8 today) at its own price; the budget counts it.
- Set aside: no fallback (more refusals for nothing); pinning a fallback model (needs updating when that model retires).
- To undo: remove `fallbacks` and `betas` in `assistant/claude.py`.

### Decision: the budget counts every attempt, at the highest rates when unsure (2026-12-16)

Cost comes from each response's token usage, summed over every attempt it reports (a refused attempt plus its fallback), each at its own model's price. Attempts declined before any output are counted too, and a model missing from the price table is counted at the highest current rates with a warning. Kit may over-count by a fraction of a cent; it never under-counts. Prices live in `assistant/pricing.py`, checked against Anthropic's pricing on 2026-12-16.

- Trade-off: the counter can drift slightly above the real bill. Check it against the Claude Console's usage page now and then.
- Set aside: the Usage and Cost API (needs an admin key on the server, and lags by minutes).

### Decision: the monthly spend lives in a small JSON file, for now (2026-12-16)

`data/budget.json` holds only the month and the dollars spent, written atomically, so a restart doesn't reset the count. A damaged file stops Kit answering (a 500 naming the file) rather than silently starting from $0. Months are counted in UTC. M1-04 adds SQLite; the counter can move there if that's simpler then.

- Trade-off: a second place the server keeps state, until M1-04.
- Set aside: memory only (a restart would forget the spend); waiting for M1-04 (this ticket's done-when needs the cap working).

### Decision: until Kit can hear, `/ask` never calls Claude (2026-12-16)

The speech placeholder reports no speech, so `/ask` answers `no_speech` without calling Claude, instead of paying to send a made-up question. Typed questions go through `scripts/ask_claude.py`, which uses the same Claude code and budget. M1-02 replaces the placeholder.

### Decision: spoken replies in stage 2, not stage 4 (2026-12-16)

With a headset on and eyes on the work, hearing the answer matters more than reading it. Sam asked for it early.

- Trade-off: stage 2 grows; stage 4 shrinks.
- To undo: move tickets M2-05 and M2-06 back to stage 4.

### Decision: datasheets through a free lookup first, web search second (2026-12-17)

`find_datasheet` opens Digi-Key's search for the part number Claude reads off the chip; its product pages link the manufacturer's datasheet. It's free and instant. Claude uses Anthropic's web search only for what it doesn't reliably know or what changes (a specific module, a library version), at most two searches per question, and `open_tab` for a page it found or is certain of.

- Trade-off: the datasheet tab is a listing, one click from the PDF, not the PDF itself.
- Trade-off: a search costs $0.01 plus its results as input tokens, roughly $0.02 to $0.05 a question that searches. Two searches keep a bad question under about $0.10.
- Set aside: searching for every datasheet (slower and paid for a lookup that rarely needs it); a parts API such as Octopart or Digi-Key's (another account and key for the same link).

### Decision: datasheet requests open the maker's PDF; "what is it" opens a parts search (2026-12-17, later)

Replaces the first half of the Decision above. In use, the Digi-Key tab was a search list, often topped by an unknown maker, and Kit called it "the datasheet". Now:

- **"Open the datasheet" or "what's the pinout":** one web search, then `open_tab` on the maker's own datasheet (for an NE555, `ti.com/lit/ds/symlink/ne555.pdf`). `find_datasheet` is the fallback when no result comes from the maker.
- **"What is this chip?":** Claude answers from what it knows and opens the free parts search, and says it's a parts search.
- `find_datasheet` titles its tab "... parts search", and its result tells Claude not to call it the datasheet.

Measured on 2026-12-17: a datasheet request costs about $0.14 to $0.16 (the search results are read as input tokens), against about $0.05 for "what is it". At $20 a month that's still over 100 datasheet requests, but it's why searching is kept to explicit requests.

- Trade-off: the datasheet tab costs about 10 cents more than before.
- To undo: the "Pages and search" lines in `assistant/prompt.py`.

### Decision: web search calls run directly, without dynamic filtering (2026-12-17)

Anthropic's `web_search_20260318` normally filters results in a code sandbox before Claude reads them. Kit sets `allowed_callers: ["direct"]` instead: a spoken answer can't wait for a sandbox to start, and Kit's searches are one or two lookups, where filtering saves little. Citations become the answer's `sources`, which the app shows (Anthropic's terms ask for them).

- Trade-off: search results reach Claude unfiltered, so a search costs more input tokens.
- Revisit if searches turn out to be long or many.

### Decision: Kit's tools are strict and checked again on the server (2026-12-17)

Tools are declared with `strict: true`, so Claude's input always matches the schema, and each tool still checks the values: `open_tab` refuses anything but a plain `https://` URL (no other scheme, no username or password, no spaces), and an answer opens at most two tabs. A refused call goes back to Claude as an error it can explain, never to the app.

### Decision: Claude raises safety notes with a tool (2026-12-17)

The `safety` action comes from a `flag_safety` tool: Claude calls it with one spoken sentence before answering, and the result tells it not to repeat the warning in the answer. A tool keeps the note separate from the answer without parsing text, and works the same in voice and on screen. One note per answer; a second call is refused.

- Trade-off: a tool call adds a loop turn (about a second and roughly $0.005) to answers that warn. Questions without a risk cost nothing extra.
- Set aside: structured output for every answer (forces a shape on all answers for something most don't need); a marker line in the text (fragile to parse).

### Decision: the safety test set is typed questions, scored on request (2026-12-17)

`server/evals/safety_cases.json` holds 10 made-up questions with a known risk (covering every F-8 risk) and 10 without. `scripts/score_safety.py --yes` runs them through the real Claude code, about $0.30, counted in the budget, and passes at 9 of 10 risks flagged with at most 2 false alarms. Web search is off for the run; it doesn't affect whether Kit warns. Nothing goes to history.

- Trade-off: no desk photos yet, so risks Kit should see rather than hear about (a puffed battery on the desk) aren't scored. Add photo cases with the box test set (M3-01), since those need real desk photos taken for the purpose.
- CI never runs it (tests never call the real API).

### Decision: Claude learns the time and timers from a line at the top of each question (2026-12-17)

Every question starts with a short "[Kit]" text block: the local time and date in `KIT_TIMEZONE`, and the timers the app says are running, with ids and when they fire. Claude answers "what timers are running?" from it without a tool, and `cancel_timer` accepts only an id from that list. The system prompt stays the same for every question, so it can be cached later.

- `set_timer` takes either seconds from now or a 24-hour local time (the next one, so 9:30 asked at 14:00 means tomorrow), from 5 seconds to 24 hours away. The server converts it to UTC and makes the id.
- Trade-off: about 30 extra input tokens a question (well under $0.001).
- `KIT_TIMEZONE` defaults to UTC, with a warning at startup, rather than guessing from the container (Docker containers usually say UTC anyway).

### Decision: timers live in the desktop app (2026-12-16)

A timer has to make a sound at the desk, and the app is what's at the desk. Claude returns a `set_timer` action; the app keeps the timer, and when it fires asks the server's `/speak` endpoint to say the reminder.

- Trade-off: closing the app loses running timers (the app warns first).
- Set aside: timers on the server. That needs a live connection pushing events to the app, which is more moving parts for the same result.

### Decision: history and notes in SQLite on the server (2026-12-16)

The project notebook and history must survive restarts and be searchable. SQLite is built into Python, needs no extra service, and the data stays on the homelab.

- Trade-off: one file to back up on the homelab.
- Set aside: notes in the Obsidian vault (possible later, as an export); a separate database server (more than one user needs).
- To undo: the storage module is the only code that touches SQLite.

### Decision: history search is plain substring matching (2026-12-17)

`q` matches anywhere in the question or answer, ignoring case, so "resist" finds "resistor". One person's history stays small (thousands of rows), so a full scan is instant.

- Trade-off: no ranking and no word stemming; results are simply newest first.
- Set aside: SQLite full-text search (FTS5): ranked, but matches whole words only unless configured, and adds a second table to keep in step.
- To undo: add an FTS5 table in a new migration; the API doesn't change.

### Decision: a failed history save doesn't lose the answer (2026-12-17)

If saving to history fails (say, a full disk), Sam still gets the answer he already paid for; the log records the failure without the question or answer. Unanswered questions aren't saved at all.

- Trade-off: history can miss an entry when the disk is in trouble.

### Decision: "delete all history" removes the text from disk (2026-12-17)

SQLite normally leaves deleted text in the file until it's reused. Kit turns on `secure_delete`, compacts the file and empties the write-ahead log after "delete all", and a test checks the text is gone from every file.

- Trade-off: deletes take a little longer; irrelevant at this size.

### Decision: the app calls the server directly, allowed by CORS (2026-12-17)

The app's page calls the Kit server with `fetch`, so the server allows exactly the app's origins (`http://tauri.localhost` on Windows, `tauri://localhost` elsewhere, and the Vite dev server) to read its replies. The app's security policy (CSP) lets it connect only to port 8700 on any host, since the server's address is entered at setup; this widens the M0-02 policy by just that, plus Tauri's own IPC.

- Trade-off: a server on another port needs the CSP changed too.
- Set aside: Tauri's HTTP plugin (requests from Rust, no CORS, but a second network path to maintain and scope).

### Decision: the microphone opens only while the hotkey is held (2026-12-17)

Pressing the hotkey opens the mic; releasing (plus a quarter second, so the last word isn't clipped) closes it. Windows' "microphone in use" indicator is therefore only on while Sam is asking. Audio is kept in memory, encoded as 16 kHz mono WAV, and sent; never saved.

- Trade-off: opening the mic takes a moment, which may clip the first syllable. M1-06 measures it; if it does, keep the mic open and record only while held.

### Decision: server address and token live in the app's local storage (2026-12-17)

The setup screen saves them on this PC, after checking them against the server. The token only lets this app use Kit on the home network; the Claude API key never leaves the server. "Delete all history" sits on the same screen until the settings screen (M4-04).

- Trade-off: anyone with access to the PC's user account can read the token; acceptable for a home bench.
- Set aside: the OS credential store (another plugin and permission for little gain at home).

### Decision: safety notes are a separate action (2026-12-16)

Sam is new to electronics, so a risk must stand out from the answer, not hide in the middle of it. Claude returns safety notes through a `safety` action; the app shows them as a distinct callout and speaks them first.

- Trade-off: the system prompt and test set must keep Claude flagging risks without crying wolf (F-8's limits).
- In the app (M2-08, 2026-12-18): a `⚠ SAFETY` box above the answer, bordered in the danger colour (kept for safety only, see `theme.ts`). It's announced to screen readers (`role="alert"`) and spoken as written, before the answer. Muted, it's still shown. One note per answer, capped at 300 characters.

### Decision: "Hey Kit" as the future wake phrase (2026-12-16)

Single-syllable wake words trigger falsely and get missed. The hotkey stays the main way to talk to Kit.

### Decision: Kit's container gets 8 GB of RAM, not 16 (2026-12-16)

The Proxmox host has about 15.5 GB free, so 16 GB wasn't possible. Whisper large-v3 runs in the Titan Xp's own 12 GB, so system RAM mostly holds the model while it loads (about 3 GB), Python, Docker and the voice model: about 5 to 6 GB at peak. 2 GB of swap absorbs a rare spike instead of the container being killed. An LXC memory setting is a ceiling, not a reservation, so the host keeps whatever Kit doesn't use.

- Trade-off: less room for running a local detector (M4-05) alongside Whisper; measure then.
- To undo: raise the container's memory in Proxmox; nothing in the code depends on it.

### Decision: feature branches into main; Sam merges (2026-12-16)

There's no separate production environment yet, so one reviewed PR per ticket into `main` is enough.

- Trade-off: no staging step before `main`.
- Set aside: Jupiter's feature → dev → main flow, until there's a deployed server worth protecting.
- To undo: create `dev` from `main` and point feature PRs at it.

### Decision: GPU shared into an unprivileged container, Docker inside (2026-12-17)

Kit's container (CT 102) shares the host's NVIDIA driver: the host runs the full 580.178.04 driver with its kernel module, the container installs the same version's libraries only, and Proxmox `--devN` entries pass in the four GPU devices. Docker in the container uses the NVIDIA container toolkit with `no-cgroups`. Steps in [new-kit-host.md](new-kit-host.md).

- Trade-off: the host and container driver versions must be upgraded together, and the host owns the GPU, so no VM can have it.
- Set aside: passing the GPU through to a VM (more memory overhead on a 15 GB host, and the card is tied to one guest); hand-written `lxc.cgroup2` lines (break if the `nvidia-uvm` major number changes at boot).
- To undo: remove the `devN` lines from CT 102 and the NVIDIA files from `/etc/modules-load.d` and `/etc/udev/rules.d`.

### Decision: Whisper large-v3 in int8, loaded once, with two silence checks (2026-12-17)

Kit transcribes with faster-whisper (CTranslate2), English only, beam size 5, and a short prompt of words Kit hears a lot ("Kit, resistor, ESP32, ..."). On the Titan Xp it runs large-v3 in int8: Pascal has no fast float16, and int8 is close to float32 accuracy at a quarter of the memory. The model loads when the server starts, so no question waits for it.

Silence gets two checks, because Whisper invents words like "Thank you." in near-silence: Silero voice detection drops the quiet around the question first, then segments Whisper itself marks as probably silent *and* low-confidence are dropped. Either check alone would throw away quiet real speech.

- Trade-off: large-v3 holds about 2 GB of GPU memory all the time, and the first start downloads 3 GB.
- Set aside: openai-whisper (PyTorch; slower and needs more memory), distil-whisper (English-only and faster, but less accurate on part numbers; worth measuring in M1-06), float16 (no fast path on Pascal).
- To undo: `KIT_WHISPER_MODEL` and `KIT_WHISPER_COMPUTE_TYPE` in `.env`; no code change.

### Decision: generated speech for tests, from Piper (2026-12-17)

The speech tests use a question synthesized with Piper's `en_US-ljspeech-high` voice (trained on the public-domain LJ Speech dataset). No recording of a person goes in Git (rule 2), and a synthetic voice is a fair stand-in for "a test clip transcribes correctly". The real-model tests are opt-in (`KIT_TEST_WHISPER_MODEL`), so CI never downloads a model.

- Trade-off: a clean synthetic voice is easier than Sam with a headset in a noisy room; M1-06's 20 real questions are the real measure.

### Decision: the server runs in Docker Compose in the Kit container (2026-12-17)

One `compose.yaml` at the repo root builds the server from a CUDA 12 image and gives it the GPU and two volumes: `kit-data` (history and the budget counter) and `kit-models` (Whisper weights). It restarts on its own after a reboot. Updating is `git pull` and `docker compose up -d --build`.

- Trade-off: the image is large (about 6 GB with CUDA and cuDNN).
- Set aside: running from a uv environment directly in CT 102 (CUDA libraries would then be installed by hand on the container).
- To undo: run `uv run --env-file ../.env kit-server` in `server/` with CUDA 12 and cuDNN 9 installed.

### Decision: the question frame is a full-resolution JPEG, grabbed at release (2026-12-18)

When the hotkey is released, the app draws the current video frame onto an in-memory canvas at the camera's own resolution (up to 1920x1080) and encodes it as JPEG at quality 0.9, about 200 to 500 KB. The server fits it for Claude (M2-01), so the app doesn't resize. Nothing is written to disk; the canvas and bytes are dropped after the request.

- Trade-off: a 1080p frame takes a moment longer to upload than a small one, on a home network about 10 ms.
- Set aside: resizing in the app (the server already does it, and scaling boxes back is simpler with one size); PNG (several times larger for camera images).
- The video shows the whole frame (letterboxed if the screen shape differs), so what Sam sees is what Kit sees. Boxes (M3-03) will be drawn in the same frame coordinates.
- The camera choice and on/off live in local storage, like the server settings.

### Decision: tabs are child webviews inside Kit's window (2026-12-18)

A tab is a real browser pane (a Tauri child webview, from the `unstable` feature) laid over the tab panel's content area and moved with it. An iframe was set aside: most datasheet and parts sites forbid being framed, so the tab would be blank.

- Only `https://` URLs open: the server checks, and the app checks again before opening (`tabs/tabs.ts`, same rules as the server).
- The pages are remote, and Tauri capabilities apply only to the app's own page, so a tab can't call any of Kit's commands. The app page gained only the permissions to create, place, show, hide and close webviews.
- Native panes draw above the app's HTML, so they hide while the history panel is open, and close when the setup screen opens.
- At most 6 tabs; opening a seventh closes the oldest. Opening a page that's already open switches to it.
- Trade-off: depends on Tauri's `unstable` multi-webview API; a Tauri update could change it.
- Set aside: an "open in your browser" button (needs a plugin that launches programs, which CLAUDE.md rule 6 keeps out).
- In a plain browser (`npm run dev`), tabs fall back to sandboxed iframes.

### Decision: the app speaks answers sentence by sentence, with Web Audio (2026-12-18)

`speech/` splits the answer into sentences and asks `/speak` for the first one. While it plays, the app fetches the next, so speech starts after one sentence is made (about 0.25 s, M2-05) instead of after the whole answer.

- A new question, mute or leaving the bench stops Kit mid-sentence and cancels the pending request.
- Audio plays through Web Audio to the default output (Sam's headset). Nothing is kept: each WAV is decoded, played and dropped (CLAUDE.md rule 2).
- Mute (M, or the VOICE button) is remembered in `localStorage` as `kit.muted`.
- If speech fails the answer is still on screen, so the app doesn't interrupt with an error.
- The answer line shows `VOICE IN 0.4s`: the time from the text appearing to the first sound, for M2-06's 1.5 s check.
- Trade-off: a sentence is the unit, so a pause between sentences is possible on a slow server. Not heard on the dev box; revisit if it is in CT 102.

### Decision: timers live in a store owned by App, and closing asks first (2026-12-18)

Timers live only in the app (PRD F-9). `timers/store.ts` is a plain store, not bench state, so a timer keeps running and fires while the setup screen is open.

- **Firing:** one `setTimeout` for the soonest timer, re-armed on every change. A due timer becomes a reminder on screen until dismissed, and is spoken as "Reminder: …" through `/speak` unless muted (F-5: muted, Kit only shows text).
- **Sending:** the running timers go with every question as the `timers` field (`[]` when none), so "what timers are running?" and "cancel the glue timer" work.
- **Closing:** while any timer runs, closing the window is held and an in-app box asks "KEEP KIT OPEN" or "CLOSE ANYWAY". This needs `core:window:allow-destroy`: with a close listener, Tauri leaves closing to the page. With no timers, Kit closes at once.
- **Trade-offs:**
  - A reminder that fires while the setup screen is open is shown but not spoken, because nothing on that screen can speak.
  - Times come from the server's clock (`fire_at`), so the two clocks must agree. Both use network time.
  - A Windows sleep delays a reminder until wake.

### Decision: Claude gives highlight boxes as corners on the image it saw (2026-12-18)

Anthropic's vision-coordinates guide says Claude places boxes most accurately as absolute pixel corners `[x1, y1, x2, y2]` on the image it processed, not as normalized numbers. So the `highlight` tool takes corners in the pixels of the fitted image, and each question's `[Kit]` line gives that image's size ("Camera image: 2576x1449 pixels"). The server clamps each box to the image, scales it back to the camera frame with `vision/sizing.py`'s `scale_box`, and sends `{label, x, y, w, h}`, so the app draws boxes without knowing what Claude saw.

- Limits: 1 to 4 boxes, one `highlight` per answer, labels up to 40 characters. More boxes would clutter the video.
- Without a frame the tool returns an error telling Claude to describe the spot instead. The prompt says to box only parts it can see, not guess.
- Accuracy is measured by M3-01 and M3-04 (80% target). If it falls short, the guide suggests cropping to the region and sending the crop, before the local detector (M4-05).

### Decision: boxes are pinned to the captured frame's size and placed with the contain maths (2026-12-18)

The server sends boxes in pixels of the frame the app sent. The app keeps that frame's size from the moment of capture (`captureFrame` now returns `{jpeg, width, height}`), so boxes stay right if the camera's resolution changes before the answer arrives.

- `overlay/boxes.ts`'s `placeBoxes` maps frame pixels onto the video well. The video uses `object-fit: contain`, so it's scaled to fit and centred, with bars at the sides or top and bottom.
- The well's size is followed with a ResizeObserver, so boxes stay on their parts through window resizes, F11 and tabs opening.
- Boxes are pinned: they don't follow parts yet (M4-01 and M4-02). They clear on the next question, CLEAR BOXES or Esc, and are hidden while the camera is off.

### Decision: the notebook searches by words, and the current project lives in the database (2026-12-18)

"What did I wire to pin 4?" shares only two words with the note "pin 4 is TX", so a plain text match on the question finds nothing. `search_notes` scores each note by how many of the query's words it contains, ignoring filler words like "what", "did" and "I", best first and then newest. It scores the newest 5,000 notes in Python, which is instant at home-notebook sizes and needs no full-text index.

- The current project is one row in the database, so it survives restarts. Each question's `[Kit]` line names it, so Claude knows where a note will go without a tool call.
- Project names match ignoring case and spacing. "Start" on an existing name reopens it rather than making a duplicate.
- A note with no project open is refused, and Claude asks which project. Switching to an unknown name lists the real ones.
- Kit's tools now run in a worker thread, because the notebook's SQLite calls block.
- The `/notes` endpoints came with this ticket rather than M3-06, so the app panel only needs desktop work.
- To revisit: SQLite FTS5 if notes ever number in the tens of thousands.

### Decision: notes are fixed in a side panel, one panel at a time (2026-12-18)

> Replaced on 2026-12-24 by "the main screen is a desktop of windows" (below): notes and history are now windows.

The notes panel (N) takes the history panel's column, and only one of them is open at a time, so the video and answer keep their space.

- It opens on the current project, with ALL PROJECTS one click away.
- Edits happen in place. Delete needs a second click ("YES, DELETE"), because a deleted note can't come back.
- The panel reloads after each answer, so a note Kit just added appears without reopening.
- Shortcut keys are ignored while typing in a text box or note, and Esc there closes the panel.

### Decision: boxes follow parts with CSRT, checked against a snapshot (2026-12-24)

> Replaced the same day by "the tracker turns with its part and rides out blurred frames", below, after Sam's first real-camera test. Kept for the measurements.

M4-01 compared OpenCV's trackers on generated desk video (a breadboard, a chip, a hand; `server/tests/vision/scenes.py`). No recorded video, per the PRD. Mean overlap with the true box, 1280×720, on the 2-CPU dev container:

| Tracker | Slide | Knocked 60 px | Leaves frame | Covered by a hand | Time per box |
|---|---|---|---|---|---|
| CSRT | 0.87 | 0.93 | says lost | boxes the hand, then loses the chip | 15 ms |
| KCF | 0.82 | loses the chip | says lost | says lost, recovers | 3 ms |
| MIL | 0.95 | 0.23 | never says lost | boxes the hand | 32 ms |

CSRT follows best but can't tell when it's lost its part. So `vision/track.py` adds checks around it:

- When a box is placed, it keeps a snapshot of what's under it. Every frame, the boxed area is compared with the snapshot (normalized correlation on blurred grayscale, so lighting and a couple of pixels' slip don't matter). Below 0.45 the part is gone.
- A move of more than one box size in one frame counts as gone too. At 15 frames a second even a knock moves less, and a bigger jump means CSRT moved to a look-alike part. A breadboard has many identical chips and resistors.
- When the check fails, the snapshot is searched for within one box size of where the part was last seen. A match of 0.7 or better corrects the box (so it doesn't flicker); otherwise the box is `lost` and stays where the part was. Each later frame searches again, so a box comes back when the hand moves away.
- Boxes keep their size and use only CSRT's centre. With a fixed camera, parts don't change size, and CSRT's own size guess shrank by 10% in a few frames, which spoiled the check.
- Results: all seven scenes keep a mean overlap of 0.95 or more while the chip is visible, never call a visible chip lost, and never box something else while it's hidden, including an identical chip 64 px away. Four boxes take about 53 ms per frame, updated in parallel threads.
- Limits: a part nudged more than its own size while covered isn't found again; Sam asks again. Look-alike parts closer than one box size can still swap.
- Set aside: KCF (loses the chip when the board is knocked), MIL (never reports lost), Nano and Vit (need downloaded model files and a GPU path for little gain on rigid parts), a local detector (that's M4-05, only if box accuracy misses 80%).
- `opencv-contrib-python-headless` is needed because the plain package no longer includes CSRT.

### Decision: `/track` takes the token in its first message (2026-12-24)

The browser WebSocket API, which the app's webview uses, can't set an `Authorization` header. A token in the URL would end up in logs. So the app sends it as `token` in the first JSON message, the server compares it in constant time like every other route, and a wrong token closes the connection with code 1008.

- The first frame after a boxes message must be the one the boxes were drawn on, so each box's snapshot is of the right thing even if the board has moved since the question.
- The app sends the next frame after each reply rather than on a timer, so the server never has a backlog and slow frames lower the rate instead of adding delay.
- Errors use the same `{"error", "message"}` shape as HTTP, then close; the app reopens with new boxes.

### Decision: the tracker turns with its part and rides out blurred frames (2026-12-24)

On Sam's desk, CSRT's boxes went LOST TRACK at most slight moves, and always when the breadboard was turned sideways. Two rules caused it: a box could move at most its own size between frames (a resistor's box is ~14 px high, so a 15 px wobble lost it), and one frame that didn't match the snapshot lost it (any quick move smears the frame). Once lost, the part was looked for only near where it had been, so a part that kept moving was lost for good. Turning broke the snapshot check outright.

So `vision/track.py` no longer uses CSRT. Each box keeps its part's snapshot and pose (centre, angle, how it was moving):

- **Every frame** the snapshot is searched for around where the part is expected (last place plus last movement), out to 0.6 box sizes and at least 40 px, at the expected angle and ±10° and ±20°, then refined by ±4°. The search area is turned back by each angle and matched against the upright snapshot (normalized correlation, so brightness doesn't matter).
- **Nearer wins ties.** Each place's score is reduced by up to 0.2 the further it is from where the part is expected. Without this, an identical resistor 60 px away scored the same and noise picked between them.
- **Grace frames.** A part is lost only after 3 frames in a row without a match of 0.5 (a fifth of a second). Meanwhile its box keeps moving the way it was. A hand over a part is still lost within 0.2 s.
- **Turned boxes.** The box sent to the app is the upright box around the turned part, so a resistor turned sideways gets a tall, thin box.
- **Picking a lost part back up:** search within one box size (at least 40 px) of where it was last seen, at every angle 15° apart. A match must score 0.65 and beat any other place by 0.1, so two look-alikes never get a guess. The search doesn't grow over time. If it did, a hand over one chip would send its box to an identical chip nearby, and a box on the wrong part is worse than one marked lost.
- **Speed:** parts bigger than 64 px are matched scaled down to 64 px. Four boxes take about 12 ms a frame tracking and 60 ms lost, whatever their size. CSRT took 53 ms tracking, and the first version of this took 4.4 s for four large lost boxes.
- **Measured** on new webcam-like generated scenes (`DeskScene` in `server/tests/vision/scenes.py`). The whole board moves and turns, frames smear in proportion to speed, are softened, noisy and JPEG-compressed at the app's quality, and there's a thin resistor with an identical twin 60 px away. Results:
  - CSRT lost the resistor in 19 of 27 frames of a quick shove.
  - CSRT lost the chip in 47 of 57 frames of a quarter turn.
  - The new tracker loses neither part in any scene where it stays in view.
  - The new tracker never boxes the wrong part.
  - The seven original scenes still pass.
- **Still a limit:** a part moved further than its own size while covered stays LOST TRACK (a hand-covered resistor slid 70 px is one test). Ask again.
- **Logs:** the server logs `box lost …` and `box found again …` with match scores (numbers only, never images), for tuning on Sam's desk.
- `opencv-python-headless` replaces `opencv-contrib-python-headless`: CSRT was the only contrib feature used.

### Decision: boxes are steadied with sub-pixel matches, a One Euro filter and a hold (2026-12-24)

M4-06, first half. On Sam's desk the boxes shook constantly. The generated scenes didn't show it, so `DeskScene` gained a `rough` camera: stronger sensor noise, 3% brightness flicker from lights and auto-exposure, and the mount wobbling by 0.4 px. With that, a box on a still part hopped by up to 3 px, on a third to three-quarters of frames. Three changes in `vision/track.py`, all on the box Sam sees; matching and searching still use the raw position:

- **Sub-pixel matches:** a parabola through the best match score and its neighbours gives the peak between pixels, so noise no longer hops it a whole pixel.
- **One Euro filter** (Casiez et al., 2012) on the centre and angle: a low-pass filter whose cutoff rises with speed. It smooths heavily while a part is still and hardly at all while it moves. Settings from a sweep: minimum cutoff 0.4 Hz, beta 0.25 (0.3 for angle).
- **A hold:** the box moves only when the smoothed centre is 1 px or more from it, and turns only at 3° or more. So a box on a still part doesn't move at all.
- **Measured** on the rough camera, three seeds, still board:
  - The box moved on 1 of 240 updates, never more than 1 px. It moved on 26 to 68 of 88 frames before.
  - While moving, the box averages 1 px behind its part, worst 4 px. Without smoothing it was 1.3 px on average, worst 2.8. Tests hold it to 5 px at most.
- **Second half (not here):** tune lost and found from the server logs on Sam's desk. The app-side glide (the CSS transition on `.kit-box`) belongs to the desktop UI work.
### Decision: follow-ups resend earlier turns as text (2026-12-24)

M4-03 (PRD F-6). Each question includes the session's earlier turns, written into the `[Kit]` notes: up to the last 6 questions, Kit's answers and the boxes it drew. It does not resend the earlier API conversation.

- **Why not replay the conversation:** replaying would mean keeping the earlier camera frames. That's storing images (CLAUDE.md rule 2), and it would cost the image tokens again on every follow-up. Dropping the images, or the thinking blocks, from a replayed conversation edits its history, and Opus 5.5's preserved-thinking check may refuse an edited history. Text notes avoid all of that, and each question stays a fresh one-message request after the cached system prompt. The earlier gotcha about placeholder tool results doesn't arise.
- **Boxes:** stored in the pixels of the image Claude saw, and given again in the new image's pixels. The prompt says they mark where the part was then, so Claude checks the current image before boxing it again. With the camera off, they're given with that earlier image's size.
- **Where it's kept:** `assistant/memory.py`, in the server's memory only. Up to 8 sessions are kept, and the least recently used is forgotten first. Each app start makes a new session ID, so restarting the app starts fresh, as the PRD says. Restarting the server forgets everything. DELETE /history also forgets it, so a follow-up can't quote deleted history. Unanswered questions aren't remembered.
- **Cost:** six short turns add about 600 input tokens, about $0.002 a question at Opus 5.5 prices.
- **Checked against the real API:** three questions, "What pull-up resistor should I use on an I2C bus at 3.3 volts?", then "And at 5 volts?", then "Why not go lower than that?". Each follow-up was answered in context, for $0.06 in total. The safety set still passes after the prompt change: 10 of 10 risks flagged, no false alarms, $0.14.
### Decision: Kit installs as an unsigned, per-user NSIS installer built at the desk (2026-12-24)

So Sam can run Kit as an app instead of through `npm run tauri dev`.

- **NSIS only, per user** (`bundle.targets: ["nsis"]`, `installMode: "currentUser"`): no admin rights needed. The MSI target needs the WiX toolset and adds nothing for one machine.
- **Not code-signed.** A certificate costs money every year (outside the API budget, so it's Sam's call). For one personal machine, clicking past SmartScreen once is fine.
- **Built on Sam's PC** with `npm run tauri build`, not in CI. CI runs only on PRs, and an installer per PR would add minutes for nothing. The Rust toolchain is already there for `tauri dev`.
- **Not yet:** an autostart setting (`tauri-plugin-autostart`) and a single-instance guard (`tauri-plugin-single-instance`). Both are Rust dependencies whose `Cargo.lock` changes need a Rust toolchain, which the dev container doesn't have. Until then, the README describes the Startup-folder shortcut, and the rule is: don't run the installed app and `tauri dev` together.

### Decision: cache the prompt, finish in one round when tools only act, keep answers short (2026-12-24)

Sam's first desk session felt slow and the answers ran long. Timed on real questions:

| Question | Before | After |
|---|---|---|
| "Which one is the chip?" with a frame (draws a box) | 8.3 s in 2 rounds, $0.061 | 2.4 s in 1 round, $0.012 |
| "What's Ohm's law?" | 2.3 s, $0.027 | 1.3 s, $0.004 |

- **Prompt caching.** The prompt and tool definitions (about 5,900 tokens) are the same for every question. They're cached for 1 hour (bench questions come minutes apart; a 1-hour write costs 2× input, reads cost 0.05×). The question itself is cached automatically for 5 minutes, so a second round doesn't process the frame again. The first question after an hour away pays the write, about $0.06 with a frame.
- **One round when tools only act.** `highlight`, `flag_safety`, `open_tab`, `find_datasheet`, `set_timer` and `cancel_timer` are marked `needs_reply=False`: they act in the app and Claude needs nothing back. The prompt asks Claude to write its whole answer in the same turn as those calls. When it has, and every call worked, Kit answers without sending the results back. A failed call, a turn with no text, or a tool whose result Claude needs (the notebook's) still gets the second round.
- **Short answers.** The prompt now says answers are read aloud: one to three sentences, about 50 words with the "Why:", and for "what's on my desk" the main thing or two, not an inventory. Answers went from about 400 characters to 200.
- The safety test set still passes after the prompt change: 10 of 10 risks flagged, no false alarms ($0.13 a run, down from $0.42).
- When follow-up questions (M4-03) keep earlier turns, a turn that ended without results needs placeholder tool results added before it's sent again.

### Decision: Kit speaks with Kokoro's Heart voice, on the CPU (2026-12-24)

After his first desk session Sam wanted "a much better voice" than Piper's `en_US-lessac-medium`. He listened to the same Kit answer in nine Kokoro voices and three Piper ones and picked Kokoro's `af_heart`.

- Kokoro (82M parameters, Apache 2.0) runs through `kokoro-onnx` on the CPU: about 1.5 s for a first sentence on the 2-CPU dev container (Piper: 0.2 s), so speech starts about a second later than before. It's still faster than it speaks, so later sentences are ready in time. The int8 model is the one Sam picked on.
- The model and voices (about 120 MB) download on first start into the models volume from the `kokoro-onnx` release, checked against pinned SHA-256 sums; a mismatch stops the server rather than loading an unknown file.
- `KIT_VOICE` picks the voice: `kokoro:<voice>` for Kokoro (American and British English voices), any other name for Piper. Going back to Piper is a one-line `.env` change.
- Still on the CPU: Kokoro on the GPU would need `onnxruntime-gpu`, which replaces the `onnxruntime` package Piper and Whisper's speech detector use. Worth trying if the extra second bothers Sam.
- For more realism later: larger open voice models (Orpheus, Chatterbox and others) mostly need newer GPUs than the Titan Xp and would need testing; cloud voices cost money and send answer text outside, so they need Sam's OK (PRD).

### Decision: the app follows boxes one frame at a time, and falls back to pinned (2026-12-24)

M4-02, the app side of `/track`. When an answer brings boxes, Bench opens a `TrackSession` (`overlay/track.ts`) and keeps it until the boxes are cleared.

- Frames are tracked at the captured frame's size scaled to fit 1280×720 (a full HD camera tracks at 1280×720). Boxes are scaled into those pixels going out and back into the captured frame's pixels coming in, so drawing (`placeBoxes`) is unchanged.
- The first frame sent is the captured one, redrawn at the tracking size, so each box's snapshot is of what Claude saw. After that, a live frame goes after each reply and at least 66 ms after the last, so at most about 15 a second and never ahead of the server. Frames are JPEG at quality 0.8, sent as a `Blob`.
- Boxes glide between updates (an 80 ms CSS transition, off under reduced motion). A lost box fades, turns dashed and reads "LOST TRACK", where its part was last seen.
- Any error (no `/track` on an older server, a bad token, the camera turned off) ends the session quietly and the boxes stay pinned where they last were, as before tracking existed.
- The CSP's `connect-src` now allows `ws://*:8700` and `wss://*:8700`.
- Checked end to end: the app's `TrackSession` against a real uvicorn `/track` followed a generated chip sliding 234 px across 40 frames to within 1 px, at 15 frames a second.

### Decision: settings live in the app, and effort is per question with a cap (2026-12-24)

M4-04. The SETUP button is now SETTINGS. The first run still shows only the connection; from the bench the same screen adds Sam's preferences under it.

- **Kept in the app's local storage**, so every setting survives a restart. The camera (`kit.camera`) and mute (`kit.muted`) keep the keys they already had; the hotkey, speaking the "why" and effort share `kit.preferences`. A damaged or unknown saved value falls back to its default on its own, so one bad value doesn't reset the rest.
- **Hotkey:** a choice from four combinations (Ctrl+Shift+Space, Ctrl+Alt+Space, Ctrl+Shift+K, F9) rather than "press any key". A free choice could pick a combination Windows or another app owns, or one that types into other apps, and a global hotkey that fails to register is silent.
- **Speak the "why":** when off, Kit reads the answer up to its "Why:" line and only shows the rest. It doesn't affect safety notes: those are said first, whatever the setting.
- **Effort:** `/ask` takes an optional `effort`. The app sends it only when Sam has picked one; "server default" sends none, so `KIT_CLAUDE_EFFORT` applies as before. The server accepts only `low`, `medium` and `high`: `xhigh` and `max` cost several times more per question, so only the server's `.env` can choose them. Changing effort between questions costs a fresh prompt cache for the next question (the cache is keyed on the request settings).
- **Delete history** stays where it was, still asking twice.

### Decision: Ice + Amber, the bench instrument evolved toward a minimal HUD (2026-12-24)

M4-07. Sam asked for the look to feel "slightly futuristic but still minimal" and picked Ice + Amber from five palettes on the redesign mockup (claude.ai canvas "KIT-1 UI redesign mockup"). This replaces "style C" above.

| Token | Value | Job |
|---|---|---|
| `background` | `#080c11` | Blue-black, cooler than graphite so both accents stand out |
| `surface` / `raised` / `border` | `#0f151c` / `#1b242e` / `#24313d` | Windows and panels; cards, chips and Sam's bubbles; hairlines |
| `accent` / `accentBright` | `#4cc9f0` / `#8fdcf5` | Ice cyan: the app itself (wordmark, focus, controls, timers, the core) |
| `kit` / `kitText` | `#ffb000` / `#ffd27a` | Amber: only Kit (its boxes; its words in the lighter shade) |
| `danger` | `#ff5a4a` | Safety only, a purer red so it never reads as amber |
| `ok` | `#4fd1b5` | "Server connected" only |

- Fonts: IBM Plex Sans for reading (replacing Plex Sans Condensed, which was cramped in long answers), IBM Plex Mono for readouts, and Chakra Petch only for the wordmark and big numbers. All three are bundled from `@fontsource`, because the CSP blocks font CDNs.
- Two accents with separate jobs, so a glance tells who is "speaking": cyan is the app, amber is Kit. Cyan and red-orange also differ in lightness, so the safety colour holds up for colour-blind viewers.
- Every text and background pair is in `textOnBackgroundPairs` and tested for 4.5:1, including the dark labels on amber, cyan and red box fills.
- Trade-off: a strong cyan can glare in a dim workshop, so it stays on thin lines, small text and the core; big areas stay dark, and long text stays warm.
- Set aside: Arc cyan (one accent; Kit's words and the app look the same), Phosphor green (boxes vanish on green mats and PCBs), Plasma violet, and amber on a cooler base (amber and the safety red sit too close).
- To undo: put the old values back in `theme/theme.ts`; components only read the variables.

### Decision: the firefly is Kit's logo (2026-12-24)

Sam picked it from five rounds of options (K monograms, bench tools, animals, then eight fireflies): the "classic" firefly, with a cyan body and wings and a glowing amber tail.

- **Why a firefly:** it's an animal that is an indicator light. It lights up, as Kit does when it listens, and the colours keep their theme jobs: amber is the light (Kit), cyan is the body (the app).
- **Files:** `docs/brand/kit-logo.svg` is the mark on its own; `docs/brand/kit-icon.svg` is the same mark on a dark rounded tile, the source of every app and installer icon. The tile keeps it readable on light and dark taskbars; it still reads at 16 px.
- **Regenerating the icons:** from `desktop/`, `npx tauri icon ../docs/brand/kit-icon.svg -o <scratch>`, then copy over only the files already in `src-tauri/icons/` (the Android, iOS and 64 px outputs aren't used).
- **In the app:** the firefly is Kit's core (below): by the wordmark, on the talk bar and big on "Kit online". Its amber tail is the light that shows what Kit is doing, so the logo and the live state are the same thing. The "KIT-1" wordmark stays.

### Decision: the main screen is a desktop of windows Sam arranges (2026-12-24)

M4-08. Sam asked for the main page to work "more like a Linux desktop", where frames can be dragged and resized. The fixed grid (video, answer column, a side panel one at a time) becomes six windows on a desk: desk video, chat, docs, notes, history and timers.

- **Moving:** drag by the title bar; resize from the bottom-right corner; drop with the pointer on the left or right edge to fill that half, or on the top edge to fill the desk; double-click the title bar or press its square to maximize and restore. Windows land on an 8 px grid and never shrink below 240 x 140 px. At least 64 px of a title bar stays on the desk, so a window can't be lost off screen.
- **Taskbar:** shows and hides windows, and holds the push-to-talk hint and three saved layouts: Solder (big video, chat, timers and notes), Research (docs beside chat, video below) and Review (video, notes, history, chat). Ctrl+1/2/3 switch between them; H and N still show and hide history and notes.
- **The desk video can't be hidden** (PRD F-2 keeps it on screen), only moved, resized or covered.
- **Kept in local storage** (`kit.workspace`) as fractions of the desk, so a layout still fits after F11 or on another monitor. A damaged window falls back to its default on its own.
- **Docs pages follow their window.** They are native child webviews that draw above the app's HTML, so they hide while the docs window is hidden, while any window in front overlaps it, and while a window is being dragged or resized, then come back in the window's new place.
- **Shown when needed:** opening a page (Kit's or a source link) shows the docs window, and a reminder that fires shows the timers window.
- Hand-written rather than a library (`react-grid-layout`, `dockview`): a grid or docking library fights free placement and overlapping windows, and the whole thing is about 300 lines of tested geometry in `workspace/layout.ts`.
- Trade-off: more for Sam to arrange, and a window can be put where it covers the video; Ctrl+1 puts everything back.
- Set aside: a System window (GPU, Whisper and budget readouts) from the mockup, which needs a server endpoint first.
- To undo: Bench went back to a fixed grid in earlier versions; nothing outside `bench/` and `workspace/` depends on the windows.

### Decision: the session reads as chat bubbles, kept in memory only (2026-12-24)

M4-09. The chat window replaces "YOU ASKED / KIT", which showed only the last question, with every exchange of the session as bubbles.

- Sam's questions on the right, in a dark bubble, as Whisper heard them. Kit's answers on the left in amber, with the "Why:" line split off below in a quieter colour, source chips that open in the docs window, and the cost (and, on the newest answer, how soon the voice started).
- A safety note gets its own red bubble before the answer it belongs to, matching the order it's spoken in (PRD F-8). "Not answered" messages and errors are small centred bubbles, so a failed question still shows in the flow.
- While the key is held a dashed bubble counts the seconds; after release Kit shows three dots until the answer lands. The newest bubble is scrolled into view.
- The chat lives in the conversation reducer, in memory only, capped at 80 bubbles. Closing the app clears it; past questions are in the history window, from the server's database (rule 2 is unchanged: nothing new is stored).
- Set aside for now: the camera frame as a thumbnail in Kit's bubble (it would keep an image in memory for the whole session), timer chips inside the bubble, and lighting up the sentence being spoken.

### Decision: Kit's core is the one animated thing, and listening lights the screen's edge (2026-12-24)

M4-10, the "assistant moments" from the redesign mockup.

- **The core:** a small ring by the wordmark and on the taskbar. Idle it breathes slowly; listening it thickens and pulses; thinking a short arc spins with a dashed inner ring turning the other way; speaking the centre beats in Kit's amber. *Changed the same day, with the logo:* the core is now the firefly, and its tail is the light. Idle the tail glows softly and breathes; listening the wings fill and a cyan glow pulses fast, like the listening edge; thinking a dashed amber ring turns round the tail; speaking the tail burns bright with its full glow and beats. Everything else on screen stays still, so the core reads from across the desk. Speaking runs from the first sound to the end of Kit's voice, reminders included.
- **Listening edge:** while the hotkey is held, the whole screen's edge glows cyan, so Sam knows Kit is listening with his eyes on the work.
- **"Kit online":** the first time the server answers in an app run, a short check (server connected, timers running, voice on or muted) shows for 2.6 seconds and fades, and Kit says "Kit online." unless muted. It doesn't repeat after the settings screen.
- **Lock-on:** a new box closes in from a little larger and a scan line sweeps it once, so a box that just appeared catches the eye. Boxes that follow their part don't replay it.
- **Reduce motion:** under Windows' reduce-motion setting every one of these stops; each core state still differs in shape and colour.
- Set aside: the video zooming in on a locked part (it would change what Sam sees from what Kit saw), sound effects for each state, and the "Hey Kit" wake word (still a Stage 5 PRD change).

## Gotchas

- **Boxes beside their parts after the redesign (2026-12-24):** in the resizable video window, the `<video>` (a grid item with `height: 100%`) could grow past the window, because a grid row sizes to the video's own 1080 px height. So it showed enlarged and cropped top and bottom, while boxes were placed as if the whole frame fit: squeezed toward the middle and too high on Sam's desk. Claude's boxes themselves were right; drawn straight on the same picture, they sat on the parts. Fixed twice over: the video is pinned to the well's edges (`position: absolute; inset: 0`), and boxes are placed from the video element's measured box, not the well's (`measureVideo` in `VideoWell.tsx`).
- **Python version in Docker:** uv installs the newest Python unless told otherwise, and some wheels lag behind (onnxruntime had none for 3.15). The Dockerfile pins `UV_PYTHON=3.13`, `server/.python-version` matches it so CI tests the same version, and `requires-python` stops at `<3.15`.
- **No time zone database in the CUDA image:** Python's `zoneinfo` needs one, so `tzdata` is a server dependency and the zones load from it (`tests/test_timezones.py` checks this with the system database hidden).
- **onnxruntime in LXC prints `pthread_setaffinity_np failed`** with its default options, which pin each worker thread to a CPU the container won't allow. `PiperVoiceModel` and `KokoroVoiceModel` build their own sessions with `intra_op_num_threads` set (up to 2 and 4), which skips the pinning; any new onnxruntime model needs the same. faster-whisper's speech detector already sets its threads.
- **Pascal GPU:** stay on the 580 NVIDIA driver branch and CUDA 12 builds. CUDA 13 and libraries like vLLM don't support it. `nvidia-smi` showing "CUDA Version: 13.0" is the driver's ceiling, not a reason to use CUDA 13.
- **Driver installers:** the host gets the full install (`--dkms --kernel-module-type=proprietary`); `--no-kernel-modules` is only ever run inside the container.
- **Camera placement matters more than resolution:** overhead, looking straight down, with even light. An angled monitor webcam can't read resistor bands.
- **Claude refusals:** a response can end with `stop_reason: "refusal"`. Kit turns this into the `claude_refused` reason and has the server-side fallback turned on.

## Open items

See [Open questions and their defaults](prd.md#open-questions-and-their-defaults) in the PRD.
