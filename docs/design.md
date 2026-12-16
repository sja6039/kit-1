# KIT-1 design

## Goal

A desktop assistant for working at an electronics bench. You talk to it, it can see the desk, and it answers by talking, **pointing** (boxes on the camera image) and **showing** (docs, datasheets and links in tabs).

Official name **KIT-1**; it responds to **"Kit"**. Desktop only for now (no phone app).

## Architecture

```
Windows desktop (Tauri app)                 Homelab (Proxmox LXC, Titan Xp)
┌─────────────────────────────┐             ┌──────────────────────────────────┐
│ Hotkey (push-to-talk)       │             │ Kit server (Python, FastAPI)     │
│ Mic recording               │  audio +    │  ├─ Whisper (speech → text, GPU) │
│ Camera snapshot (overhead)  │──snapshot──►│  ├─ Claude API (reasoning,vision)│
│                             │             │  ├─ Tools (see below)            │
│ Camera view + box overlay   │◄─answer +───│  ├─ Later: local detector (GPU)  │
│ Doc/link tabs               │  actions    │  └─ Later: text-to-speech        │
└─────────────────────────────┘             └──────────────────────────────────┘
```

- **The desktop app is thin.** It captures audio and images, sends them to the server, and carries out the *actions* in the reply. It never holds the Claude API key.
- **The server does the heavy work.** It runs on the homelab, uses the GPU for local models, and holds the API key.
- **Network:** the desktop and homelab are on the same home network, so the desktop calls the server directly. Tailscale is optional, for use away from home.

## One request, start to finish

1. You hold the hotkey and speak. The app records audio and, if the camera is on, takes a snapshot when you let go.
2. The app sends `POST /ask` with the audio and the snapshot.
3. The server transcribes the audio with Whisper (GPU).
4. The server calls Claude with the transcript, the snapshot and the tool definitions, and runs the tool loop (see Tools).
5. The server returns **text plus a list of actions**:
   ```json
   {
     "text": "Top left, brown-black-orange. That's 10kΩ.",
     "actions": [
       {"type": "highlight", "boxes": [{"label": "10kΩ", "x": 412, "y": 188, "w": 96, "h": 40}]},
       {"type": "open_tab", "url": "https://…/datasheet.pdf", "title": "Datasheet"}
     ]
   }
   ```
6. The app shows the text, draws the boxes on the frozen snapshot, and opens the tabs.

## Claude

- **Model:** `claude-opus-5-5` (Claude Opus 5.5, $4 / $20 per million input/output tokens). Best balance of vision quality and cost in the current lineup. Swapping models is a one-line config change.
- **Effort:** start at `low` or `medium` (Opus 5.5 defaults to `medium`) to keep replies quick. This is a conversation, not a long task. Tune it with real questions.
- **Approach:** the Messages API with a tool loop we run on the server. A hosted agent service (Anthropic's Managed Agents) was considered and not chosen, because Kit needs fast turnaround, its tools run on the homelab and desktop, and some actions need your approval mid-loop.
- **Refusals:** handle `stop_reason: "refusal"` and turn on the server-side fallback, so a rare refusal doesn't leave Kit silent.
- **Rough cost:** a question with a full-resolution snapshot is roughly 8–10k input tokens and a few hundred output tokens, about **$0.04–0.05**. A voice-only question is about **$0.01**. Prompt caching of the system prompt and tool definitions cuts this further.

### Images and boxes

- Claude can return **bounding boxes as pixel coordinates** on the image it was sent.
- Current models process images up to **2576 px on the long edge and 4784 visual tokens**. Larger images are resized silently, which shifts every coordinate.
- **Rule:** the server resizes each snapshot to the exact size Claude will use *before* sending, so coordinates come back in a known frame. It then scales boxes to the original snapshot for display. (Helper: `resized_size()` from Anthropic's vision-coordinates guide.)
- Ask for **absolute pixel coordinates** in the prompt, not 0–1000 normalized values; Claude is better at pixels.
- **Precision:** Claude's boxes may be loose on tiny parts (resistors, SMD chips, single pins). If so, stage 4 adds a local detector on the Titan Xp that tightens each box (see "Later").

## Tools

Claude decides when to use these. Each returns its result to Claude, and those marked *action* also add an entry to the reply's action list for the desktop.

| Tool | Kind | What it does |
|---|---|---|
| `highlight` | action | Boxes (pixel coords + short label) to draw on the snapshot |
| `open_tab` | action | Open an `https://` link in an in-app tab |
| `find_datasheet` | server | Look up a part number and return a datasheet link |
| `web_search` | Anthropic server tool | General look-ups (pinouts, specs, docs) |

**Safety rules for actions**
- `open_tab` accepts only `https://` URLs. Kit never opens local files, runs programs or touches the desktop beyond its own window.
- Optional setting: require a click before a tab opens.
- Camera images are sent to the Claude API only when you ask a question. Nothing is recorded continuously or stored by default.

## Speech

- **Speech → text:** Whisper on the Titan Xp (`faster-whisper`). A larger model is affordable on 12 GB of video memory, which helps with part numbers and jargon.
- **Text → speech (stage 4):** a local voice model on the homelab. Text-only replies until then.
- **Wake word "Kit" (later):** one syllable is hard to detect reliably, so the wake phrase will be **"Hey Kit"**. The hotkey stays the main way to talk to it.

## Hardware

- **Camera:** mounted **overhead, looking straight down**, with even lighting. This matters more than resolution for reading resistor bands and chip markings. A 4K webcam on an arm, or a phone on an overhead mount used as a webcam.
- **GPU:** Titan Xp (Pascal, 12 GB). Use the last driver branch that supports Pascal (580 series) and CUDA 12 builds. Check driver support for the Proxmox kernel before installing. The GPU is shared into the Kit container through LXC device mapping, so other containers can use it too.

## Tech choices

| Area | Choice | Why |
|---|---|---|
| Desktop app | Tauri 2 + TypeScript (React) | Light on Windows; hotkeys, always-on-top window, camera through the webview |
| Server | Python + FastAPI | Whisper, detection models and the Anthropic Python SDK are all Python |
| Claude SDK | `anthropic` (official Python SDK) | |
| Speech → text | `faster-whisper` on CUDA | Fast on GPU, good accuracy |
| Server container | Docker in its own LXC with the GPU | Isolated from Duet's dev environment |

## Later (not in the first stages)

- **Local box refinement:** Claude names what to point at and roughly where; an open-vocabulary detector on the Titan Xp (Grounding DINO, OWLv2, YOLO-World or Florence-2) finds the exact box near that spot.
- **Live overlay:** boxes follow parts on the live camera feed.
- **Conversation memory** across questions ("and the one next to it?").
- **Local-only mode** for questions that shouldn't leave the house.
- **Phone access**, if wanted later (Tailscale + a small web app).

## Open questions

- Snapshot resolution vs. cost and speed: full 2576 px or smaller? Measure with real parts.
- In-app tabs vs. the normal browser for docs?
- Should `open_tab` require a click by default?
