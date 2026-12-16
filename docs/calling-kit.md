# Calling the Kit server

How the desktop app (or a script) asks Kit a question, and what comes back.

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

The app carries these out in order. Box coordinates are pixels on the snapshot the app sent.

| `type` | Fields | What the app does |
|---|---|---|
| `highlight` | `boxes`: list of `{label, x, y, w, h}` | Draws labeled boxes on a frozen copy of the snapshot |
| `open_tab` | `url` (always `https://`), `title` | Opens the page in a new tab in the side panel |

An unknown `type` is skipped, so a newer server works with an older app.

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
