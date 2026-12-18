# Speech fixtures

Generated audio only, never a recording of a person (CLAUDE.md rule 2).

| File | What it is | How it was made |
|---|---|---|
| `question.wav` | "Kit, what's the resistor value for a red LED on five volts?" (16 kHz, mono, 16-bit, with 0.5 s of silence each side) | Synthesized with [Piper](https://github.com/OHF-Voice/piper1-gpl) using the `en_US-ljspeech-high` voice (trained on the public-domain LJ Speech dataset), then resampled from 22.05 kHz to 16 kHz |
