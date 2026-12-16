# KIT-1: agent instructions

KIT-1 ("Kit") is a desktop voice and vision assistant for an electronics desk: a Tauri app on Windows and a Python server on a homelab GPU.

## Read these first, in order

1. [docs/prd.md](docs/prd.md): what to build, what not to, and **when to decide alone vs. ask Sam**
2. [docs/kit-1-design.md](docs/kit-1-design.md): the stack and the dated decisions
3. [docs/build-plan.md](docs/build-plan.md): tickets, in order
4. [docs/contributing.md](docs/contributing.md): workflow, code conventions, checks
5. [docs/repo-layout.md](docs/repo-layout.md) and [docs/calling-kit.md](docs/calling-kit.md) when touching those areas

When docs disagree, the newest dated Decision in the design doc wins, then the PRD, then the build plan.

## How to work

- One ticket per PR, branched from `main`, ticket ID in the title. **Open the PR; never merge it.** Then start the next ticket that doesn't depend on unmerged work.
- Finish each ticket to the PRD's [definition of done](docs/prd.md#definition-of-done-every-ticket), including docs in the same PR.
- Follow the PRD's "Decide alone" and "Always ask Sam first" lists. Record significant choices as a dated Decision in the design doc.

## Non-negotiable rules

1. **Secrets live only in `.env`.** The Claude API key is on the server only. Never in Git, the desktop app, logs or docs.
2. **Camera images and audio are never stored**, anywhere. History and notes (text only) live in the server's SQLite database and never in Git, logs or test fixtures. Tests use synthetic images, generated audio and made-up notes.
3. **Stay in budget:** $20 / month of Claude API use; ask before any single run likely to cost over $5. Tests never call the real API.
4. **Use the official `anthropic` Python SDK** and check current API details against Anthropic's docs, not memory.
5. **Resize snapshots before sending to Claude, and scale boxes back.** Never let the API resize silently.
6. **`open_tab` accepts only `https://` URLs.** Kit never opens local files or runs programs on the desktop.
7. **Pascal GPU (Titan Xp, 12 GB):** CUDA 12 builds only.
