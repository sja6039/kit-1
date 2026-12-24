<p align="center"><img src="docs/brand/kit-icon.svg" width="120" alt="KIT-1 logo: a firefly with a cyan body and a glowing amber tail"></p>

# KIT-1

A voice and vision assistant for an electronics desk: you ask out loud, it looks at the desk, answers and explains, boxes the parts it means, opens their datasheets, and flags anything unsafe. It answers to **"Kit"**.

> **Status (2026-12-18):** building stages 1 and 2. Kit hears spoken questions (Whisper, M1-02) and answers them with Claude within the monthly budget, sees camera frames sent with them, finds datasheets and searches the web, flags safety risks, sets timers, and keeps a searchable history. The desktop app shows the live desk video, sends the frame at hotkey release with the question, opens datasheets and pages in tabs beside it, speaks answers (safety notes first), keeps timers, and shows answers, sources and history; it runs on Windows. See [Status and known gaps](#status-and-known-gaps).

## Guides

| I want to... | Read |
|---|---|
| Know what Kit must do, and what it won't | [docs/prd.md](docs/prd.md) |
| Know why it's built this way | [docs/kit-1-design.md](docs/kit-1-design.md) |
| See what gets built next | [docs/build-plan.md](docs/build-plan.md) |
| Call the Kit server (from the desktop app or a script) | [docs/calling-kit.md](docs/calling-kit.md) |
| Find my way around the code, or add a tool | [docs/repo-layout.md](docs/repo-layout.md) |
| Make a change and open a PR | [docs/contributing.md](docs/contributing.md) |
| Set up the homelab host and Kit's GPU container | [docs/new-kit-host.md](docs/new-kit-host.md) |

## How it works

```mermaid
sequenceDiagram
    actor You
    participant App as Desktop app (Windows)
    participant Server as Kit server (homelab, GPU)
    participant Claude as Claude API
    You->>App: Hold hotkey, ask a question
    App->>Server: POST /ask (audio + desk snapshot)
    Server->>Server: Whisper turns speech into text
    Server->>Claude: Question + snapshot + tools
    Claude-->>Server: Answer, boxes, links to open
    Server-->>App: Text + actions
    App-->>You: Shows answer, draws boxes, opens tabs
```

The desktop app only captures and displays. The server on the homelab does the work: speech-to-text on the Titan Xp GPU, and the calls to Claude. The Claude API key lives only on the server.

## Repo layout

| Folder | What's there |
|---|---|
| `server/` | Python server: HTTP API, Claude tool loop, tools, speech, image handling |
| `desktop/` | Tauri app for Windows: hotkey, mic, camera, box overlay, doc tabs |
| `docs/` | One doc per job (see Guides) |
| `scripts/` | Small scripts: typed questions, scoring test sets (these cost money) |

Full tree and the recipes for adding things: [docs/repo-layout.md](docs/repo-layout.md).

## Run it locally

On a machine without the GPU, set `KIT_WHISPER_MODEL=base.en` in `.env`: it hears well and transcribes in under a second on a CPU. The Kit container runs `large-v3` on the GPU through Docker; see [docs/new-kit-host.md](docs/new-kit-host.md#7-run-the-kit-server).

**Server** (any machine with [uv](https://docs.astral.sh/uv/)), about 5 minutes the first time:

```sh
cp .env_example .env                   # then fill in two values in .env:
#   ANTHROPIC_API_KEY  from the Claude Console (platform.claude.com, API keys)
#   KIT_CLIENT_TOKEN   made with:
python3 -c "import secrets; print(secrets.token_urlsafe(32))"

cd server
uv run --env-file ../.env kit-server   # listens on port 8700
curl http://localhost:8700/health      # {"status":"ok","version":"0.1.0"}
```

The first start downloads the Whisper model into `server/data/models` (about 150 MB for `base.en`, 3 GB for `large-v3`).

To call `/ask`, see [Try it with curl](docs/calling-kit.md#try-it-with-curl). If the server stops with `... is not set`, the `.env` path is wrong or that value is empty.

**Ask Claude a typed question** (skips speech; about $0.01 to $0.05 each, counted in the monthly budget):

```sh
cd server
uv run --env-file ../.env python ../scripts/ask_claude.py "What's Ohm's law?"
```

**Score Kit's safety warnings** (PRD F-8; 20 questions, about $0.30, only when you mean to):

```sh
uv run --env-file ../.env python ../scripts/score_safety.py --yes
```

It prints each question, whether Kit warned, and PASS when at least 9 of 10 risks were flagged with at most 2 false alarms.

`ask_claude.py` prints the answer, its cost and this month's spend. `Not answered: claude_unavailable` means Claude couldn't be reached; the server log line above it says why (often the API key).

**Desktop app** (Windows, with [Node.js LTS](https://nodejs.org/) and [Rust](https://rustup.rs/)):

```sh
cd desktop
npm install
npm run tauri dev                      # opens the KIT-1 window
```

On first run it asks for the server's address (like `192.168.1.50`; port 8700 is assumed) and the token (`KIT_CLIENT_TOKEN` from the server's `.env`), and checks both before saving. Then hold **Ctrl+Shift+Space**, speak, release. **M** mutes or unmutes Kit's voice, **H** shows or hides the history window, **N** the notes window, **Ctrl+1/2/3** switch between the Solder, Research and Review layouts, **Esc** clears Kit's boxes, **F11** toggles full screen, **SETTINGS** changes the server, the push-to-talk hotkey, the camera, Kit's voice (on or off, and whether it reads out the "Why"), how hard Claude thinks, or deletes all history. Every setting is kept across restarts. Windows asks once whether KIT-1 may use the microphone.

The main screen is a desktop of windows (desk video, chat, docs, notes, history, timers): drag one by its title bar, resize it from its bottom-right corner, drop it on the left or right edge to fill that half, or on the top edge to fill the screen (double-click the title bar to maximize or restore). The chat window shows the session as bubbles, yours on the right and Kit's on the left, with a safety note in its own red bubble before the answer it belongs to. The taskbar at the bottom shows and hides windows; the desk video can't be hidden. Where everything sits is kept across restarts.

Kit's core, the firefly by the wordmark and on the talk bar, shows what Kit is doing with its tail light: a soft breathing glow when ready, filled wings and a fast cyan pulse while listening (and the screen's edge glows), a ring turning round the tail while thinking, and a bright beating glow while speaking. "Kit online" shows for a moment the first time the server answers.

### Install it on Windows

`npm run tauri dev` is for working on the app. To use Kit day to day, build the installer once and run it:

```sh
cd desktop
npm install
npm run tauri build    # a few minutes the first time
```

That leaves `desktop/src-tauri/target/release/bundle/nsis/KIT-1_0.1.0_x64-setup.exe`. Run it:

- It installs for your Windows user only, so it doesn't need admin rights. KIT-1 then appears in the Start menu.
- The installer isn't code-signed, so Windows SmartScreen warns the first time: choose **More info**, then **Run anyway**.
- The installed app keeps its own settings, apart from `tauri dev`'s: enter the server address and token once more.
- **Start with Windows:** press Win+R, type `shell:startup`, and put a shortcut to KIT-1 in that folder.
- **Update:** `git pull`, `npm run tauri build` again, then run the new installer. Settings are kept.
- **Uninstall:** Windows Settings, then Apps.
- Don't run the installed app and `tauri dev` at the same time: they'd fight over the hotkey and the camera.
- The installed app has no developer console (right-click, Inspect). For diagnosing, use `tauri dev`.

## Tests and checks

Every PR runs all checks in CI (`.github/workflows/checks.yml`), and `main` only accepts PRs that pass. The commands to run them yourself are in [docs/contributing.md](docs/contributing.md#checks-before-every-pr).

## Status and known gaps

| Area | Homelab server | Desktop app |
|---|---|---|
| Push-to-talk questions | Whisper, then Claude, on `/ask` | Hotkey, recording, answer view |
| Kit sees the desk (one frame per question) | Frames fitted and sent to Claude | The frame at hotkey release goes with the question |
| Doc and link tabs | `open_tab`, `find_datasheet`, web search with sources | Docs window (up to 6 pages), shown when Kit opens one; sources listed with the answer |
| Live video | n/a (stays on the desktop) | Fills the main area; camera picker, on/off toggle, CAMERA ON indicator |
| Highlight boxes (pinned, then following parts) | `highlight` tool: boxes scaled back to camera-frame pixels; `/track` follows parts | Labeled boxes on the live video that follow their parts as the board moves, fading with LOST TRACK when a part is hidden; cleared by the next question, CLEAR BOXES or Esc |
| Spoken replies | `POST /speak` with Kokoro's Heart voice on the CPU (units spelled out); Piper voices still selectable | Speaks each answer sentence by sentence through the headset; mute with M |
| Safety callouts | `flag_safety` tool, prompt rules, test set and scoring script | A ⚠ SAFETY box above the answer, spoken before it |
| Timers and reminders | `set_timer`, `cancel_timer`, running timers read with each question | Countdown list, reminders shown and spoken, sent with each question, warns before closing |
| Project notebook | Start and switch projects, note and search by voice; `/notes` and `/projects` | Notes window (N): by project, search, edit, delete |
| Follow-up questions | The session's last 6 questions, answers and boxes go to Claude as text with each question; kept in memory only, forgotten on DELETE /history | Nothing to do: "and the one next to it?" just works until the app restarts |
| History | Saved and searchable (`GET /history`) | History window (H) with search |

Known gaps (2026-12-17): the server runs on the dev container until it's started in the Kit container with `docker compose` ([docs/new-kit-host.md](docs/new-kit-host.md#7-run-the-kit-server)). The app uses Tauri's default icon until Kit has its own.



## Contributing

Branch from `main`, one ticket per PR, Conventional Commits, and docs change in the same PR as the behaviour. Full rules: [docs/contributing.md](docs/contributing.md).

## License

[MIT](LICENSE)
