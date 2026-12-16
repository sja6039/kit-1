# KIT-1

A voice and vision assistant for an electronics desk: you ask out loud, it looks at the desk, answers and explains, boxes the parts it means, opens their datasheets, and flags anything unsafe. It answers to **"Kit"**.

> **Status (2026-12-16):** building stage 1. The server checks questions on `/ask` (M1-01); speech and Claude aren't connected yet. See [Status and known gaps](#status-and-known-gaps).

## Guides

| I want to... | Read |
|---|---|
| Know what Kit must do, and what it won't | [docs/prd.md](docs/prd.md) |
| Know why it's built this way | [docs/kit-1-design.md](docs/kit-1-design.md) |
| See what gets built next | [docs/build-plan.md](docs/build-plan.md) |
| Call the Kit server (from the desktop app or a script) | [docs/calling-kit.md](docs/calling-kit.md) |
| Find my way around the code, or add a tool | [docs/repo-layout.md](docs/repo-layout.md) |
| Make a change and open a PR | [docs/contributing.md](docs/contributing.md) |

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
| `scripts/` | Small scripts CI and setup run |

Full tree and the recipes for adding things: [docs/repo-layout.md](docs/repo-layout.md).

## Run it locally

The server checks questions on `/ask` but can't answer them yet (speech and Claude come next); the app shows the empty layout.

**Server** (any machine with [uv](https://docs.astral.sh/uv/)), about 5 minutes the first time:

```sh
cp .env_example .env                   # then set KIT_CLIENT_TOKEN in .env, made with:
python3 -c "import secrets; print(secrets.token_urlsafe(32))"

cd server
uv run --env-file ../.env kit-server   # listens on port 8700
curl http://localhost:8700/health      # {"status":"ok","version":"0.1.0"}
```

To send it a question, see [Try it with curl](docs/calling-kit.md#try-it-with-curl). If it stops with `KIT_CLIENT_TOKEN is not set`, the `.env` path is wrong or the value is empty.

**Desktop app** (Windows, with [Node.js LTS](https://nodejs.org/) and [Rust](https://rustup.rs/)):

```sh
cd desktop
npm install
npm run tauri dev                      # opens the KIT-1 window
```

## Tests and checks

Every PR runs all checks in CI (`.github/workflows/checks.yml`), and `main` only accepts PRs that pass. The commands to run them yourself are in [docs/contributing.md](docs/contributing.md#checks-before-every-pr).

## Status and known gaps

| Area | Homelab server | Desktop app |
|---|---|---|
| Push-to-talk questions | Planned | Planned |
| Kit sees the desk (one frame per question) | Planned | Planned |
| Doc and link tabs | Planned | Planned |
| Live video | n/a (stays on the desktop) | Planned |
| Highlight boxes (pinned, then following parts) | Planned | Planned |
| Spoken replies | Planned | Planned |
| Safety callouts | Planned | Planned |
| Timers and reminders | Planned | Planned |
| Project notebook | Planned | Planned |
| History | Planned | Planned |

Known gaps (2026-12-16): the homelab has no GPU container or Docker yet (M0-01). The app uses Tauri's default icon until Kit has its own.

## Contributing

Branch from `main`, one ticket per PR, Conventional Commits, and docs change in the same PR as the behaviour. Full rules: [docs/contributing.md](docs/contributing.md).

## License

[MIT](LICENSE)
