# Repo layout

Where things live, and the recipes for adding to Kit. Entries marked with a ticket ID don't exist yet; that ticket creates them.

> **Status (2026-12-17):** server has `/ask` with Whisper (M1-02) and Claude, history, camera-frame fitting (M2-01), tools (M2-03), safety notes (M2-07) and timers (M2-09); desktop records with the hotkey and shows answers and history (M1-05).

## Tree

```text
kit-1/
  README.md                 # front door: what, guides, status
  CLAUDE.md                 # rules for coding agents
  LICENSE                   # MIT
  .env_example              # setting names only, never values
  compose.yaml              # runs the server in the Kit container, with the GPU and two volumes
  server/                   # Python server, runs on the homelab
    pyproject.toml          # dependencies and tool settings (ruff, pyright, pytest)
    uv.lock                 # exact dependency versions
    evals/                  # test sets (made-up questions; never real history or photos)
    src/kit_server/
      main.py               # wiring only: settings, tool registry, HTTP app
      settings.py           # reads .env into one typed Settings object
      answers.py            # what Kit says back: answers, actions, reason codes
      api/
        app.py              # builds the HTTP app and wires routes
        ask.py              # POST /ask: request checks, then speech, then the assistant
        auth.py             # the shared client token
        history.py          # GET and DELETE /history
        speak.py            # POST /speak
        notes.py            # GET /projects, GET /notes, PATCH and DELETE /notes/{id}
        track.py            # the /track WebSocket: token, boxes, frames in, box positions out
        errors.py           # one JSON shape for every error
        uploads.py          # audio and image checks (pure)
      assistant/
        claude.py           # the Claude tool loop: request, tools, refusals, errors
        prompt.py           # the system prompt ("How Kit should talk")
        pricing.py          # dollars from token usage, per model
        budget.py           # this month's spend, kept in data/budget.json
        recording.py        # saves every answered question to history
        memory.py           # earlier questions in the app session, for follow-ups (text, in memory)
      tools/                # one file per tool, plus base.py (Tool, Toolbox, URL checks, the question's Situation) and kit.py (Kit's toolbox); highlight.py boxes parts
      evals/                # scoring for test sets that measure Kit against the PRD
      speech/
        whisper.py          # speech to text with faster-whisper; the model loads once at startup
        voice.py            # text to speech with Kokoro (default) or Piper; spells out units ("220 Ω" → "220 ohms")
      storage/              # SQLite: the only module that touches the database
        database.py         # opens data/kit.db and runs schema migrations in order
        history.py          # save, list and search, delete all
        notebook.py         # projects, notes, the current project; word search
      vision/               # pure, no I/O
        sizing.py           # the size Claude processes an image at; scaling boxes back
        frames.py           # decode a frame, fit it, build the image block
        track.py            # follows one box: its part's snapshot, searched for near where expected, at a few angles
    tests/                  # mirrors src/kit_server/, one test file per module
      speech/fixtures/      # generated speech (Piper), never a recording of a person
      vision/scenes.py      # generated desk video (a breadboard, moving chips, a hand) for tracker tests
    Dockerfile              # CUDA 12 image for the Kit container (CT 102)
    data/                   # runtime data: kit.db (SQLite) and budget.json; git-ignored
  desktop/                  # Tauri app for Windows
    package.json            # scripts: typecheck, lint, format, test, build
    src/                    # React UI
      App.tsx               # setup until the server is known, then the bench
      theme/                # the one home for colors and type (Ice + Amber), plus a contrast check
      bench/                # the main screen and the question state (a tested reducer)
      core/                 # Kit's core ring and its four states (idle, listening, thinking, speaking)
      startup/              # the "Kit online" check shown once per run
      chat/                 # this session as chat bubbles (ChatLog.tsx)
      workspace/            # the desktop of windows: layout maths and saved layouts (layout.ts), one window (Window.tsx)
      audio/                # microphone recording and WAV encoding (16 kHz mono)
      ptt/                  # the push-to-talk hotkey
      api/                  # client for the Kit server
      settings/             # server address and token, Sam's preferences (preferences.ts); the settings screen
      camera/               # live video, camera picker and on/off; grabs the question frame (memory only)
      tabs/                 # the tab panel: https-only tab state, native child webviews (host.ts)
      speech/               # speaking answers: sentence splitting, the play queue, mute
      notes/                # the notes panel: list by project, search, edit, delete
      testing/              # test helpers only (a KitClient whose calls all fail)
      timers/               # timers: the store (fires reminders), countdown list, close warning
      overlay/              # Kit's boxes: reading highlight actions, placing them on the video; track.ts follows them through /track
      history/              # the history panel
      actions/              # (M2-04) one file per action handler, plus registry.ts
      video/                # (M2-02) live camera feed, question frame, box overlay
    src-tauri/              # Rust: the window and the global-shortcut plugin; nothing else
      tauri.conf.json       # window, security policy (CSP), bundle
      icons/                # app and installer icons, generated from docs/brand/kit-icon.svg
      capabilities/         # what the web app may ask Rust to do; core only for now
  docs/                     # one doc per job (see README Guides)
    brand/                  # the firefly logo (kit-logo.svg) and app icon source (kit-icon.svg)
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
