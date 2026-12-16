# KIT-1

A voice and vision assistant for the electronics desk. Answers to **"Kit"**.

Hold a hotkey and ask a question. Kit hears you, looks at your desk through an overhead camera, answers, draws boxes around the parts it's talking about, and opens datasheets and docs in tabs beside the camera view.

```
┌──────────────────────────────────┬───────────────────────┐
│  Camera view                     │  Tabs                 │
│   ┌──────────┐                   │  [ESP32 pinout] [Data…│
│   │ 10kΩ  ◄──┼─ highlight box    │                       │
│   └──────────┘                   │  (datasheet / docs)   │
├──────────────────────────────────┴───────────────────────┤
│ 🎤 "Kit, which one is the 10k resistor?"                  │
│ 💬 "Top left, brown-black-orange. Highlighted it."        │
└───────────────────────────────────────────────────────────┘
```

## Parts

| Part | Runs on | Does |
|---|---|---|
| `desktop/` | Windows PC (Tauri app) | Hotkey, microphone, camera, overlay boxes, doc tabs |
| `server/` | Homelab (Python, Titan Xp) | Speech-to-text, Claude calls, tools, later local detection and text-to-speech |

## Docs

- [`docs/design.md`](docs/design.md): how it works and the decisions behind it
- [`docs/plan.md`](docs/plan.md): build stages and checklists

Status: **planning**. Nothing is built yet.
