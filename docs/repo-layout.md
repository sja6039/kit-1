# Repo layout

Where things live, and the recipes for adding to Kit. Folders marked *(M0-02)* are created by that ticket.

> **Status (2026-12-16):** layout agreed; code folders not created yet.

## Tree

```text
kit-1/
  README.md                 # front door: what, guides, status
  CLAUDE.md                 # rules for coding agents
  LICENSE                   # MIT
  .env_example              # setting names only, never values
  server/                   # (M0-02) Python server, runs on the homelab
    pyproject.toml
    src/kit_server/
      main.py               # wiring only: settings, tool registry, HTTP app
      settings.py           # reads .env into one typed Settings object
      api/                  # HTTP routes, request checks, reason codes
      assistant/            # Claude tool loop, system prompt, budget counter
      tools/                # one file per tool, plus registry.py
      speech/               # Whisper transcription and the local voice model
      storage/              # SQLite: history and project notes (only module that touches the database)
      vision/               # image fitting and coordinate scaling (pure, no I/O)
      tracking/             # OpenCV tracker behind the /track WebSocket
    tests/                  # mirrors src/kit_server/, one test file per module
    Dockerfile
    data/                   # SQLite database at runtime; git-ignored
  desktop/                  # (M0-02) Tauri app for Windows
    src/                    # React UI
      actions/              # one file per action handler, plus registry.ts
      api/                  # client for the Kit server
      video/                # live camera feed, question frame, box overlay
    src-tauri/              # Rust: hotkey and window only
  docs/                     # one doc per job (see README Guides)
  scripts/                  # small scripts CI and setup run
  .github/
    pull_request_template.md
    workflows/              # (M0-02) checks.yml
```

## Rules

| Folder | Rule |
|---|---|
| `server/src/kit_server/main.py` | Wiring only. No logic. |
| `tools/` | One tool per file. A tool is a value with `name`, `description`, `input_schema` and a `run` function, built by a function that takes its dependencies. |
| `vision/` | Pure functions: no files, network or clock. Fast tests. |
| `assistant/` | Takes the Claude client and the clock as arguments, so tests pass fakes and nothing calls the real API. |
| `desktop/src/actions/` | One handler per action `type`. Unknown types are skipped. |
| `desktop/src-tauri/` | Only what needs Rust: global hotkey, window behaviour. Everything else is TypeScript. |

## Recipe: add a tool

**Time:** about 30 minutes plus the PR checks.

1. Add `server/src/kit_server/tools/<name>.py` with a `make_<name>(…deps)` function that returns the tool.
2. Add `server/tests/tools/test_<name>.py`, with fakes for anything the tool calls.
3. Register it in `server/src/kit_server/main.py`.
4. If it produces an action for the app, add the action to the table in [calling-kit.md](calling-kit.md#actions) and follow the next recipe.
5. If it can't do what was asked in an expected way, return a reason code and add it to the [reason code table](calling-kit.md#reason-codes).

## Recipe: add an action to the app

1. Add `desktop/src/actions/<type>.ts` exporting a handler.
2. Add a test beside it (`<type>.test.ts`).
3. Register it in `desktop/src/actions/registry.ts`.
