# Calling the Kit server

How the desktop app (or a script) asks Kit a question, and what comes back, plus the endpoints for speech, history and notes.

> **Status (2026-12-16):** planned contract; not implemented yet. Ticket M1-01 builds it. The example below is illustrative until then, and gets replaced with a real call.

## Endpoint and auth

- `POST http://<kit-server>:8700/ask`, on the home network only
- Header `Authorization: Bearer <token>`, where the token is `KIT_CLIENT_TOKEN` from the server's `.env`
- Never put the token in a URL or a log line. A leaked token lets anyone on the network spend the API budget; change it on both machines if that happens.

## Request

`multipart/form-data` with these fields:

| Field | Type | Required | Rules | Example |
|---|---|---|---|---|
| `audio` | file | Yes | WAV, 16 kHz mono, up to 60 seconds | `question.wav` |
| `image` | file | No | JPEG or PNG, up to 10 MB. Leave out when the camera is off. | `snapshot.jpg` |
| `session_id` | string | Yes | One ID per app session; groups follow-up questions | `"b1f0…"` |
| `timers` | JSON string | No | The app's running timers, so Kit can list or cancel them: list of `{id, label, fire_at}` | `[{"id":"t1","label":"check the glue","fire_at":"2026-12-16T18:10:00Z"}]` |

## Response

Always JSON with status 200 when the request was understood, whether or not Kit could answer.

**Answered:**

```json
{
  "answered": true,
  "transcript": "Kit, which one is the 10k resistor?",
  "text": "Top left, brown-black-orange. That's 10 kΩ.",
  "actions": [
    {"type": "highlight", "boxes": [{"label": "10 kΩ", "x": 412, "y": 188, "w": 96, "h": 40}]}
  ],
  "cost_usd": 0.043
}
```

**Not answered:**

```json
{
  "answered": false,
  "reason": "no_speech",
  "message": "I didn't hear anything. Hold the hotkey while you speak."
}
```

## Actions

The app carries these out in order. Box coordinates are pixels on the frame the app sent with the question.

| `type` | Fields | What the app does |
|---|---|---|
| `highlight` | `boxes`: list of `{label, x, y, w, h}` | Draws labeled boxes on the live video; with `/track` open, they follow the parts |
| `open_tab` | `url` (always `https://`), `title` | Opens the page in a new tab in the side panel |
| `safety` | `message` | Shows a safety callout above the answer and speaks it first |
| `set_timer` | `id`, `label`, `fire_at` (UTC time) | Starts a timer; when it fires, shows `label` and speaks it through `/speak` |
| `cancel_timer` | `id` | Stops that timer |

When several actions come back, the app runs `safety` first, then the rest in order. An unknown `type` is skipped, so a newer server works with an older app.

## Other endpoints

All need the same `Authorization` header.

| Endpoint | Does | Returns |
|---|---|---|
| `POST /speak` | Turns `{"text": "…"}` into speech with the local voice model | `audio/wav` |
| `GET /history?q=…` | Past questions and answers, newest first; `q` searches them | JSON list of `{asked_at, transcript, text}` |
| `DELETE /history` | Deletes all history | 204 |
| `GET /notes?project=…&q=…` | Project notes, optionally searched | JSON list of `{id, project, text, noted_at}` |
| `PATCH /notes/{id}` | Changes a note's `text` | The note |
| `DELETE /notes/{id}` | Deletes one note | 204 |

## Tracking boxes on live video (`/track`)

A WebSocket the app opens only while boxes are on screen, so the boxes follow parts as they move. Planned for ticket M4-01.

1. The app connects to `ws://<kit-server>:8700/track` with the same `Authorization` header.
2. It sends one JSON message with the boxes to follow: `{"boxes": [{"id": "b1", "x": 412, "y": 188, "w": 96, "h": 40}], "frame_size": [1280, 720]}`, coordinates on the frames it will send.
3. It sends video frames as binary JPEG messages, about 15 per second, at 1280×720 or smaller.
4. The server answers each frame with where each box is now: `{"boxes": [{"id": "b1", "x": 418, "y": 190, "w": 96, "h": 40, "state": "tracking"}]}`. `state` is `tracking` or `lost`.
5. The app closes the connection when the boxes are cleared. The server keeps no frames.

## Reason codes

| `reason` | Meaning | What to do |
|---|---|---|
| `no_speech` | The recording had no speech in it | Show `message`; ask again holding the hotkey while speaking |
| `audio_unreadable` | The audio file couldn't be decoded | App bug: check the recording format matches the request table |
| `image_unreadable` | The image couldn't be decoded | App bug: check the snapshot encoding; the question can be retried without `image` |
| `budget_reached` | This month's Claude spend hit `KIT_MONTHLY_BUDGET_USD` | Show `message`; Sam raises the cap or waits for next month |
| `claude_refused` | Claude declined the question | Show `message`; rephrasing usually helps |
| `claude_unavailable` | Claude didn't respond in time or returned an error | Retry once after a few seconds; if it keeps happening, check the server log |

## Errors

Check them in this order.

| Status | Meaning | What to do |
|---|---|---|
| 401 | Missing or wrong token | Check `KIT_CLIENT_TOKEN` matches on both machines |
| 400 | A field is missing or breaks the rules above | The body says which field; fix the request |
| 413 | Audio or image too large | Shorten the recording or shrink the snapshot |
| 500 | Server bug | The body has a short id; find it in the server log |

## Try it with curl

```sh
curl -s http://kit-server:8700/ask \
  -H "Authorization: Bearer $KIT_CLIENT_TOKEN" \
  -F audio=@question.wav -F image=@snapshot.jpg -F session_id=test-1
```
