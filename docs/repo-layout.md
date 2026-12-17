# Repo layout

Where things live, and the recipes for adding to Kit. Entries marked with a ticket ID don't exist yet; that ticket creates them.

> **Status (2026-12-17):** server has `/ask` with Claude (M1-01, M1-03), history (M1-04), camera-frame fitting (M2-01) and the first tools (M2-03); some in review. Desktop: see the README.

## Tree

```text
kit-1/
  README.md                 # front door: what, guides, status
  CLAUDE.md                 # rules for coding agents
  LICENSE                   # MIT
  .env_example              # setting names only, never values
  server/                   # Python server, runs on the homelab
    pyproject.toml          # dependencies and tool settings (ruff, pyright, pytest)
    uv.lock                 # exact dependency versions
    evals/                  # test sets (made-up questions; never real history or photos)
    src/kit_server/
      main.py               # wiring only: settings, tool registry, HTTP app
      settings.py           # reads .env into one typed Settings object
      answers.py            # what Kit says back: answers, actions, reason codes
      placeholders.py       # stand-in for speech until M1-02; then deleted
      api/
        app.py              # builds the HTTP app and wires routes
        ask.py              # POST /ask: request checks, then speech, then the assistant
        auth.py             # the shared client token
        errors.py           # one JSON shape for every error
        uploads.py          # audio and image checks (pure)
      assistant/
        claude.py           # the Claude tool loop: request, tools, refusals, errors
        prompt.py           # the system prompt ("How Kit should talk")
        pricing.py          # dollars from token usage, per model
        budget.py           # this month's spend, kept in data/budget.json
      tools/                # one file per tool, plus base.py (Tool, Toolbox, URL checks) and kit.py (Kit's toolbox)
      evals/                # scoring for test sets that measure Kit against the PRD
      speech/               # (M1-02) Whisper transcription and the local voice model
      storage/              # (M1-04) SQLite: history and project notes (only module that touches the database)
      vision/               # pure, no I/O
        sizing.py           # the size Claude processes an image at; scaling boxes back
        frames.py           # decode a frame, fit it, build the image block
      tracking/             # (M4-01) OpenCV tracker behind the /track WebSocket
    tests/                  # mirrors src/kit_server/, one test file per module
    Dockerfile              # (stage 1, when the server first runs on the GPU host)
    data/                   # runtime data: budget.json now, the SQLite database from M1-04; git-ignored
  desktop/                  # Tauri app for Windows
    package.json            # scripts: typecheck, lint, format, test, build
    src/                    # React UI
      App.tsx               # the screen's layout
      theme/                # the one home for colors and type (style C), plus a contrast check
      actions/              # (M2-04) one file per action handler, plus registry.ts
      api/                  # (M1-05) client for the Kit server
      video/                # (M2-02) live camera feed, question frame, box overlay
    src-tauri/              # Rust: window now, global hotkey from M1-05
      tauri.conf.json       # window, security policy (CSP), bundle
      capabilities/         # what the web app may ask Rust to do; core only for now
  docs/                     # one doc per job (see README Guides)
  scripts/                  # typed questions and test-set runs (call Claude; cost money)
    ask_claude.py           # ask Claude a typed question through the server's code
  .github/
    pull_request_template.md
    workflows/checks.yml    # every check, on every PR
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
3. Add it to `make_kit_toolbox()` in `server/src/kit_server/tools/kit.py`.
4. If it produces an action for the app, add the action to the table in [calling-kit.md](calling-kit.md#actions) and follow the next recipe.
5. If it can't do what was asked in an expected way, return a reason code and add it to the [reason code table](calling-kit.md#reason-codes).

## Recipe: add an action to the app

1. Add `desktop/src/actions/<type>.ts` exporting a handler.
2. Add a test beside it (`<type>.test.ts`).
3. Register it in `desktop/src/actions/registry.ts`.
