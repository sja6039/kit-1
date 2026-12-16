# Contributing

How a change gets from an idea to `main`. The same rules apply to people and to coding agents.

> **Status (2026-12-16):** workflow agreed. Checks and CI arrive with ticket M0-02.

## Workflow

1. Pick the next ticket from the [build plan](build-plan.md).
2. Branch from `main`: `feature/<desc>`, `fix/<desc>`, `chore/<desc>` or `docs/<desc>`.
3. Commit with [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `chore:`, `refactor:`, `test:`), one logical change per commit. The body says why.
4. Run the checks below.
5. Open a PR into `main` titled with the ticket ID (`M1-02: Whisper transcription`), using the PR template.
6. Sam reviews and merges. Nobody pushes to `main` directly.

## Code conventions

**Shape of the code**

- Dependencies come in as arguments, including the Claude client and the clock. Nothing reads globals or calls the network in tests.
- Pure logic (image math, budget sums) stays free of I/O so it tests fast.
- Python: type hints everywhere, `pyright` strict. TypeScript: `strict` on.

**Answers and errors**

- An expected "no" is data, not an error: `{"answered": false, "reason": "...", "message": "..."}`.
- Every `reason` is a stable snake_case code listed in [calling-kit.md](calling-kit.md#reason-codes) with what to do next.
- `message` is written for Sam reading it at the desk: it says what to do, not what broke inside.
- Real failures raise, are logged with a short id, and return a 500 with that id.

**Comments**

- Comments say why, not what.
- Every constant and threshold carries its reason ("4784: Claude's visual token limit for this model tier; larger images get resized").

**Tests**

- Python: `server/tests/` mirrors `src/kit_server/`, one test file per module. TypeScript: `<file>.test.ts` beside the file.
- No live calls to Claude or the network in tests; fakes only. Scripts that do call Claude (like the box test set) run only when asked, and print their cost.
- A behaviour change and its tests land in the same commit. Never skip a test to get a green build.

## Checks before every PR

CI runs exactly these on every PR; all three jobs must pass before `main` accepts it.

**Time:** about a minute locally; CI takes a few more (the Windows Rust job is the slowest).

```sh
# server/  (needs uv)
uv run ruff format --check .
uv run ruff check .
uv run pyright
uv run pytest

# desktop/  (needs Node.js LTS)
npm run typecheck && npm run lint && npm run format:check && npm test && npm run build

# desktop/  (needs Rust; on Windows, or anywhere for fmt only)
cargo fmt --check --manifest-path src-tauri/Cargo.toml
cargo clippy --locked --manifest-path src-tauri/Cargo.toml -- -D warnings
```

`cargo clippy` compiles the app, which on Linux needs Tauri's system libraries (WebKitGTK). Without them, run `cargo fmt` locally and let CI's Windows job run clippy.

To fix formatting rather than check it: `uv run ruff format .` and `npm run format`.

## PR body

The [template](../.github/pull_request_template.md) asks for:

- **Summary:** the problem in a sentence or two, then a bullet per behaviour change.
- **Docs:** which docs changed. A behaviour change with no doc change is incomplete.
- **For review:** trade-offs, known gaps, anything to push on.
- **Test plan:** checkboxes for what to verify after merge.

## Secrets and personal data

- `.env_example` lists setting names; values live in `.env`, which Git ignores.
- Never put secret values, camera images, audio, history or notes in code, docs, logs, tests or commits. Refer to a secret by name (`KIT_CLIENT_TOKEN`).
- GitHub push protection blocks known key formats, but it's a backstop, not the plan.

## Writing style

Docs, commits, PR bodies and comments all follow the same rules: lead with the point, plain words, tables for anything compared or looked up, every failure says what to do, date every status and decision, and give time estimates on how-tos.
