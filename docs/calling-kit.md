# Calling the Kit server

How the desktop app (or a script) asks Kit a question, and what comes back, plus the endpoints for speech, history and notes.

> **Status (2026-12-18):** `/ask` checks requests, auth and reason codes as below (M1-01), transcribes the question with Whisper (M1-02), and Claude answers (M1-03) with camera frames (M2-01), tools that open datasheets and pages, plus web search (M2-03), safety notes (M2-07) and timers (M2-09, server side). `no_speech` now means Whisper heard no words. `/history` (M1-04), `/speak` (M2-05), `/notes` (M3-05) and `/track` (M4-01; the app side is M4-02) work.

## Endpoint and auth

- `POST http://<kit-server>:8700/ask`, on the home network only
- Header `Authorization: Bearer <token>`, where the token is `KIT_CLIENT_TOKEN` from the server's `.env`
- The token must be at least 32 characters; the server won't start without one. Make one with `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`
- The token is checked before the request body is read, so a request without it costs nothing
- Web pages may call the server only from the desktop app's own origins (`http://tauri.localhost`, `tauri://localhost`) and the dev server (`http://localhost:1420`); scripts and curl aren't affected
- Never put the token in a URL or a log line. A leaked token lets anyone on the network spend the API budget; change it on both machines if that happens.

## Request

`multipart/form-data` with these fields:

| Field | Type | Required | Rules | Example |
|---|---|---|---|---|
| `audio` | file | Yes | WAV, 16 kHz mono, up to 60 seconds | `question.wav` |
| `image` | file | No | JPEG or PNG, up to 10 MB. Leave out when the camera is off. | `snapshot.jpg` |
| `session_id` | string | Yes | One ID per app session; Kit remembers the session's last 6 questions, answers and boxes (text only, in the server's memory) for follow-ups, so make a new one when the app starts. 1 to 100 letters, digits, `-` or `_` | `"b1f0…"` |
| `timers` | JSON string | No | The app's running timers, so Kit can list or cancel them: list of at most 50 `{id, label, fire_at}`; `fire_at` must include a time zone (`Z` for UTC) | `[{"id":"t1","label":"check the glue","fire_at":"2026-12-16T18:10:00Z"}]` |
| `effort` | string | No | How hard Claude thinks: `low`, `medium` or `high` (Sam's setting, M4-04). Leave out for the server's `KIT_CLAUDE_EFFORT`. Higher is slower and costs more; `xhigh` and `max` are refused here and only settable in `.env` | `"medium"` |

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
  "sources": [],
  "cost_usd": 0.043
}
```

`cost_usd` is what this question cost in Claude API use, in US dollars, including any tool turns, web searches ($0.01 each) and any refusal fallback to another model. It's already added to the month's total.

`sources` lists the pages an answer drew on when Claude searched the web: `{url, title}`, always `https://`, each once, in the order cited. It's empty when Claude didn't search. Anthropic's terms ask that answers built on search results show their sources, so the app shows these with the answer (M2-04).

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
| `highlight` | `boxes`: 1 to 4 `{label, x, y, w, h}` in pixels of the frame the app sent (already scaled back from what Claude saw); labels up to 40 characters | Draws labeled boxes on the live video; with `/track` open, they follow the parts. At most one per answer, and only when a frame came with the question. |
| `open_tab` | `url` (always `https://`), `title` | Opens the page in a new tab in the side panel. At most two per answer. |
| `safety` | `message` | Shows a safety callout above the answer and speaks it first. At most one per answer. |
| `set_timer` | `id`, `label`, `fire_at` (UTC time) | Starts a timer; when it fires, shows `label` and speaks it through `/speak`. The server makes the `id` (like `t-3fa2c1`); send it back in `timers` while the timer runs. At most 3 per answer. |
| `cancel_timer` | `id` | Stops that timer |

When several actions come back, the app runs `safety` first, then the rest in order. An unknown `type` is skipped, so a newer server works with an older app.

## Other endpoints

All need the same `Authorization` header.

| Endpoint | Does | Returns |
|---|---|---|
| `POST /speak` | Turns `{"text": "…"}` into speech with the local voice model | `audio/wav` |
| `GET /history` | Past questions and answers, newest first; see [History](#history) | `{items, next_before}` |
| `DELETE /history` | Deletes all history | 204 |
| `GET /projects` | The notebook's projects and the current one; see [Notes](#notes) | `{names, current}` |
| `GET /notes?project=…&q=…` | Project notes, optionally searched | JSON list of `{id, project, text, noted_at}` |
| `PATCH /notes/{id}` | Changes a note's `text` | The note |
| `DELETE /notes/{id}` | Deletes one note | 204 |

## Speak

`POST /speak` with `Content-Type: application/json` and the token:

```json
{"text": "Unplug it first: there's mains voltage inside."}
```

- `text`: 1 to 2000 characters, not blank; no other fields. A bad body is a 400 naming `text`.
- Returns `audio/wav`: mono, 16-bit, at the voice's rate (22,050 Hz for the default voice). `Cache-Control: no-store`.
- Units are spelled out before speaking ("220 Ω" is said "220 ohms", "14 mA" "14 milliamps"), so send the answer text as shown.
- **Send one sentence at a time** and play each as it arrives, requesting the next while the current one plays. A sentence takes about 0.2 to 0.3 seconds to make, so speech starts quickly even for a long answer.
- Nothing is stored or logged except the character count and timing.

## History

Every answered question is saved on the server, text only: what Kit heard and what it answered. Unanswered questions (any `reason`) aren't saved.

`GET /history` takes these query parameters, all optional:

| Parameter | Rules | Does |
|---|---|---|
| `q` | Up to 200 characters | Keeps entries whose question or answer contains it, ignoring case (`resist` finds "resistor") |
| `limit` | 1 to 200; default 50 | Entries per page |
| `before` | An entry `id` | Starts after that entry: pass the last page's `next_before` |

```json
{
  "items": [
    {"id": 42, "asked_at": "2026-12-16T18:10:00Z", "transcript": "Kit, what's Ohm's law?", "text": "V = IR. ..."}
  ],
  "next_before": null
}
```

`next_before` is null on the last page. `asked_at` is UTC. `DELETE /history` removes every entry and returns 204; the text is overwritten in the database file, not just hidden.

## Notes

Kit keeps a notebook per project (PRD F-10). Claude starts and switches projects and adds notes through its tools when Sam asks; these endpoints let the app list, fix and delete them. Text only, and only in the server's database.

- `GET /projects`: `{"names": ["Clock", "LED cube"], "current": "LED cube"}`, names in alphabetical order. `current` is null before Sam starts a project.
- `GET /notes`: newest first, every note; at most 5,000. Optional `project` (exact name, ignoring case) and `q` (text the note contains, ignoring case, up to 200 characters).

  ```json
  [{"id": 7, "project": "LED cube", "text": "pin 4 is TX", "noted_at": "2026-12-15T23:10:00Z"}]
  ```

- `PATCH /notes/{id}` with `{"text": "…"}` (1 to 2000 characters, not blank; no other fields): returns the note. Its `noted_at` doesn't change.
- `DELETE /notes/{id}`: 204; the text is overwritten in the database file.
- A note that doesn't exist is a 404 `not_found` naming `id`.

## Tracking boxes on live video (`/track`)

A WebSocket the app opens while boxes are on screen, so they follow their parts as the board moves. The server keeps no frames: each is decoded, tracked and dropped.

1. The app connects to `ws://<kit-server>:8700/track`. A browser WebSocket can't send an `Authorization` header, so the token goes in the first message instead.
2. Within 10 seconds it sends one JSON text message with the token and the boxes to follow, in pixels of the frames it will send:

   ```json
   {"token": "<KIT_CLIENT_TOKEN>", "boxes": [{"id": "b1", "x": 412, "y": 188, "w": 96, "h": 40}], "frame_size": [1280, 720]}
   ```

   1 to 4 boxes, ids of 1 to 20 characters and all different, sides of at least 8 pixels, each box inside `frame_size`; `frame_size` at most 1280×720.
3. It then sends video frames as binary JPEG messages, each exactly `frame_size` and under 2 MB. **The first frame after a boxes message must be the frame the boxes were drawn on** (the snapshot sent with the question, scaled to `frame_size`): each box remembers what its part looks like from that frame.
4. The server answers every frame with where each box is now:

   ```json
   {"boxes": [{"id": "b1", "x": 418, "y": 190, "w": 96, "h": 40, "state": "tracking"}]}
   ```

   `state` is `tracking` or `lost`. A lost box keeps the position where its part was last seen (the app fades it), and turns back to `tracking` if the part reappears nearby. Boxes keep their size.
5. **Send the next frame after the reply arrives**, at most about 15 a second. Then the app never gets ahead of the server: on Kit's container a frame with four boxes takes about 50 ms.
6. To follow different boxes (a new answer), send a new boxes message (the token isn't needed again), then the frame they were drawn on. When the boxes are cleared, the app closes the connection.

If something is wrong the server sends `{"error": "…", "message": "…"}` and closes the connection:

| `error` | Close code | When |
|---|---|---|
| `unauthorized` | 1008 | Missing or wrong `token` in the first message |
| `bad_request` | 1008 | The first message wasn't the boxes as JSON, or didn't come within 10 seconds |
| `bad_request` | 1007 | A boxes message broke the rules in step 2 (`message` says which), or a frame wasn't `frame_size` |
| `image_unreadable` | 1007 | A frame isn't JPEG or couldn't be decoded |
| `too_large` | 1009 | A frame of 2 MB or more |

## Reason codes

| `reason` | Meaning | What to do |
|---|---|---|
| `no_speech` | The recording had no speech in it | Show `message`; ask again holding the hotkey while speaking |
| `audio_unreadable` | The audio file couldn't be decoded | App bug: check the recording format matches the request table |
| `image_unreadable` | The image isn't JPEG or PNG, or its contents couldn't be decoded | App bug: check the snapshot encoding; the question can be retried without `image` |
| `budget_reached` | This month's Claude spend hit `KIT_MONTHLY_BUDGET_USD` | Show `message`; Sam raises the cap or waits for next month |
| `claude_refused` | Claude declined the question | Show `message`; rephrasing usually helps |
| `claude_unavailable` | Claude didn't respond in time or returned an error | Retry once after a few seconds; if it keeps happening, check the server log |

## Errors

Check them in this order.

| Status | Meaning | What to do |
|---|---|---|
| 401 | Missing or wrong token | Check `KIT_CLIENT_TOKEN` matches on both machines |
| 400 | A field is missing or breaks the rules above, or the body isn't `multipart/form-data` | The body says which field; fix the request |
| 413 | Audio over 60 seconds, image over 10 MB, or the whole request over about 12 MB | Shorten the recording or shrink the snapshot |
| 500 | Server bug | The body has a short `error_id`; find it in the server log |

Every error has the same JSON body. `field` names the request field (or `request` for the body as a whole):

```json
{"error": "bad_request", "field": "session_id", "message": "session_id is required: 1 to 100 letters, digits, - or _"}
```

| `error` | Status |
|---|---|
| `unauthorized` | 401 |
| `bad_request` | 400 |
| `not_found` | 404 (a note id that doesn't exist) |
| `too_large` | 413 |
| `server_error` | 500 (has `error_id` instead of `field`) |

Audio in the wrong format (not 16 kHz, mono, 16-bit WAV) is a 400 that says what it got. Audio that can't be decoded at all is `audio_unreadable` (200), because that's a recording problem the app can retry.

## Try it with curl

**Time:** 2 minutes, with the server running (README, "Run it locally").

```sh
# A one-second silent test clip in the right format
python3 -c "import wave; w=wave.open('question.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(bytes(32000)); w.close()"

curl -s http://localhost:8700/ask \
  -H "Authorization: Bearer $KIT_CLIENT_TOKEN" \
  -F audio=@question.wav -F session_id=test-1
```

Output today (2026-12-16), before speech recognition is connected (M1-02):

```json
{"answered":false,"reason":"no_speech","message":"I didn't hear anything. Hold the hotkey while you speak."}
```

Add `-F image=@snapshot.jpg` to send a camera frame.
