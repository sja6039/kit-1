# KIT-1 build plan

Each stage ends with something you can use. Check items off as they're done.

## Stage 0: Setup (homelab)

- [ ] Proxmox: install the NVIDIA driver on the host (580 branch, check it supports the Proxmox kernel)
- [ ] Create a new LXC for Kit (Debian 13, ~4 cores, 16 GB RAM, 50 GB disk), with nesting + keyctl on
- [ ] Share the GPU into the Kit container; check with `nvidia-smi` inside it
- [ ] Install Docker + the NVIDIA container toolkit in the Kit container
- [ ] Claude API key for the server, stored in the server's environment (never in Git, never on the desktop)
- [ ] Overhead webcam mounted above the desk

**Done when:** `nvidia-smi` works in the Kit container and a test Claude call succeeds from it.

## Stage 1: Talk to Kit

- [ ] Server: `POST /ask` takes audio, transcribes with Whisper on the GPU, asks Claude, returns text
- [ ] Desktop: Tauri app with a push-to-talk hotkey, records the mic, shows the transcript and the reply
- [ ] Basic system prompt: who Kit is, short answers, electronics-bench focus

**Done when:** you hold the hotkey, ask "Kit, what's Ohm's law?", and the answer appears within a few seconds.

## Stage 2: Camera and tabs

- [ ] Desktop: camera view; a snapshot is taken when you release the hotkey (camera toggle on/off)
- [ ] Server: resize the snapshot to Claude's processing size and send it with the question
- [ ] Tools: `open_tab` (https only) and `find_datasheet`; Anthropic's web search tool
- [ ] Desktop: tab panel beside the camera view
- [ ] Measure cost and response time per question with real parts

**Done when:** you hold a chip under the camera, ask "Kit, what's this?", and it names the part and opens its datasheet.

## Stage 3: Highlighting

- [ ] `highlight` tool: Claude returns pixel boxes; the server scales them back to the snapshot
- [ ] Desktop: freeze-frame view with labeled boxes; clear on the next question
- [ ] Test on a real breadboard: resistors, ICs, LEDs, wires. Record how tight the boxes are.

**Done when:** "Kit, which one is the 10k resistor?" draws a box around the right resistor.

## Stage 4: Voice and polish

- [ ] Spoken replies (local text-to-speech on the homelab)
- [ ] Conversation memory within a session
- [ ] If stage 3 boxes are too loose: local detector on the Titan Xp to tighten them
- [ ] Settings: camera on/off, click-to-open tabs, effort level

## Stage 5: Later

- Live overlay that follows parts
- "Hey Kit" wake word
- Local-only mode
