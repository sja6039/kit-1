# KIT-1: agent instructions

KIT-1 ("Kit") is a desktop voice + vision assistant for an electronics bench. Read `docs/design.md` and `docs/plan.md` first; build stages in order.

## Layout

- `desktop/`: Tauri 2 + TypeScript app for Windows (hotkey, mic, camera, box overlay, tabs)
- `server/`: Python + FastAPI on the homelab (Whisper on the Titan Xp, Claude API, tools)

## Rules

1. **The Claude API key lives only on the server**, in its environment. Never in Git, never in the desktop app.
2. **Use the official `anthropic` Python SDK** with model `claude-opus-5-5` unless Sam picks another. Check current API details against the docs; don't rely on memory.
3. **Resize snapshots to Claude's processing size before sending**, and scale returned box coordinates back. Never let the API resize silently.
4. **`open_tab` accepts only `https://` URLs.** Kit never opens local files or runs programs on the desktop.
5. **No camera images, audio or transcripts in Git, logs or test fixtures.** Use synthetic test images.
6. **GPU is a Pascal Titan Xp (12 GB):** CUDA 12 builds only; no libraries that need newer GPUs (e.g. vLLM).
7. Don't add libraries or services that aren't in `docs/design.md` without asking.
