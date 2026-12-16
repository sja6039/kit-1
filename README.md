# KIT-1

A voice and vision assistant for an electronics desk: you ask out loud, it looks at the desk, answers and explains, boxes the parts it means, opens their datasheets, and flags anything unsafe. It answers to **"Kit"**.

> **Status (2026-12-16):** planning. The requirements, design and build plan are written; no code yet. See [Status and known gaps](#status-and-known-gaps).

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

Not yet: stage 1 adds this section. See [docs/build-plan.md](docs/build-plan.md).

## Tests and checks

Not yet: ticket M0-02 adds the checks and CI. The commands will be listed in [docs/contributing.md](docs/contributing.md#checks-before-every-pr).

## Status and known gaps

| Area | Homelab server | Desktop app |
|---|---|---|
| Push-to-talk questions | Planned | Planned |
| Camera snapshot | Planned | Planned |
| Doc and link tabs | Planned | Planned |
| Live video | n/a (stays on the desktop) | Planned |
| Highlight boxes (pinned, then following parts) | Planned | Planned |
| Spoken replies | Planned | Planned |
| Safety callouts | Planned | Planned |
| Timers and reminders | Planned | Planned |
| Project notebook | Planned | Planned |
| History | Planned | Planned |

Known gaps (2026-12-16): the homelab has no GPU container or Docker yet (stage 0).

## Contributing

Branch from `main`, one ticket per PR, Conventional Commits, and docs change in the same PR as the behaviour. Full rules: [docs/contributing.md](docs/contributing.md).

## License

[MIT](LICENSE)
