# Pod_Convo API

The web app talks to the server **only** through the endpoints below. Anything not listed here is not part of the API.

## Safety rules (every request)

- The server listens on `127.0.0.1` only, on one fixed port: **47474** (`POD_CONVO_PORT` overrides it, for development only).
- The `Host` header must be `127.0.0.1:<port>` or `localhost:<port>`.
- If an `Origin` header is sent, it must be `http://127.0.0.1:<port>` or `http://localhost:<port>`.
- Every request except `GET /open` must carry the `pod_convo_token` cookie.
- A request that breaks any rule gets **`403`** with a short plain-text body.

## Endpoints

### `GET /open?code=<code>`
The opening URL. `pod-convo` prints one at start (its code works for 10 min); the launcher gets a fresh one from `POST /api/code`. A code works **once**. The URL never carries the lasting token.
- Good code: sets the `pod_convo_token` cookie (HttpOnly, SameSite=Strict) to the lasting token and redirects (`303`) to `/`.
- Wrong, used or expired code: `403`.

The lasting token is made once and kept in `token` in the settings folder (mode 0600, readable only by the user), so a window left open keeps working after the server restarts.

### `GET /` and `GET /assets/*`
The prebuilt web app (HTML, JS, CSS, fonts).

### `GET /api/events`
Live updates as Server-Sent Events (`text/event-stream`). Each event:

```
event: <kind>
data: <JSON object>
```

The stream starts with `hello` (`{}`), then sends every event the server publishes. A `: keep-alive` comment comes every 15 s when it is quiet. The web app's client (`web/src/lib/events.ts`) reconnects by itself.

| Event | Data | When |
|---|---|---|
| `hello` | `{}` | First thing on every new stream. |
| `episode` | `<Episode card>` | An Episode was added or changed: status, step, % (each whole percent), error. |
| `episode_removed` | `{ "id": "<video id>" }` | An Episode was cancelled; its folder is in the Trash. |
| `problems` | `{ "problems": [ <Problem>, … ] }` | The app-wide problems changed (see `GET /api/problems`). |

Each open stream counts as one open window. The server quits itself after 30 min with no stream open and no Episode in line, working or waiting.

When the stream drops and the server doesn't answer, the web app shows the full "Pod_Convo stopped." page. It reloads once the server is back: when the stream says `hello` again, or when asking every second gets an answer.

### `GET /api/episodes`
Every Episode in the library, newest added first. Found by **scanning folders** (`<Episode folder>/<Show>/<Episode>/episode.json`); there is no index file, so a copied-in Episode folder shows up.

```json
{ "episodes": [ <Episode card>, … ] }
```

An **Episode card**:

```json
{
  "id": "1bR0gtecoHU",
  "title": "Databricks CEO: AGI Is Already Here…",
  "show": "All-In Podcast",
  "duration": 3726,
  "status": "working",
  "step": "audio",
  "progress": 46,
  "note": null,
  "steps_done": [],
  "error": null,
  "can_cancel": true,
  "warning": null
}
```

- `duration` is in seconds.
- `status`: `in_line` (waiting its turn) · `working` · `waiting` (for internet; carries on by itself) · `failed` · `ready` (every step there is so far is done).
- `step`: the step it is on, or failed at: `audio` (Get the audio), then later `transcript`, `speakers`, `summary`. `null` before the first step.
- `progress`: 0–100 while `working`, else `null`.
- `note`: while `working`, words to show instead of the step's own, else `null`. Today only `"Downloading the speech model"` (first use of a speech-to-text model; `progress` is then the download's %).
- `steps_done`: the steps finished so far, in order. Saved in `episode.json`, so after a restart the Episode resumes from the next one.
- `error`: when `failed`, `{ "message": "YouTube blocked the download.", "advice": "Wait a bit, then Retry.", "details": "<raw yt-dlp text>" }`, else `null`.
- `can_cancel`: `true` until the Transcript is done.
- `warning` is one line to show on the card, or `null` (e.g. "Made for English. This Transcript may be rough.").

Episodes are processed **one at a time, in paste order** (the line). Get the audio downloads `bestaudio[acodec=opus]/bestaudio` with no re-encode into the Episode folder as `audio.<ext>`. If it fails, the app updates yt-dlp and tries once more by itself; only then is the Episode `failed`.

Make the Transcript (`transcript`) runs local speech-to-text (Cohere Transcribe 2 Nano via mlx-audio, `verbatim`; Best = the 2B model, `"transcript_quality": "best"` in `settings.json`). Models download on first use into `<settings folder>/models/`. If the main engine fails, the hidden fallback (mlx-whisper large-v3-turbo) runs silently; only if both fail is the Episode `failed` ("Pod_Convo couldn't make the Transcript."). It writes into the Episode folder:
- `raw/speech-to-text.json`: the engine's own output (segments with word times).
- `transcript.json`: `{ "speakers": [ {"id": "S1", "name": null, "role": null, "confirmed": false} ], "lines": [ {"speaker": "S1", "start": 0.0, "end": 21.4, "text": "…", "words": [ {"text": "Welcome", "start": 0.0, "end": 0.4}, … ] }, … ] }`. Built from words and cleaned (see Find who is speaking below); a new line (paragraph) at every Speaker change, and at a sentence end followed by a ≥1 s pause, or a ≥0.3 s pause once the paragraph is 30 s long. One Speaker until Find who is speaking runs.
- `.transcript-so-far.json` (only while it runs): the same shape as `transcript.json`, built from what has been heard so far (Cohere reports each 35 s window as it goes; the Whisper fallback only at the end). Removed once `transcript.json` is written.
- `transcript.md`: the readable twin; each paragraph starts with a link `[hh:mm:ss](https://www.youtube.com/watch?v=<id>&t=<s>s)`.
- `episode.json` gains `"models": {"speech_to_text": "<model repo>"}` and `"timings": {"transcript": <seconds>}`.

Debug only: start the server with `POD_CONVO_FAIL_SPEECH=1` to make the main engine fail, so the fallback runs.

Find who is speaking (`speakers`) runs the speaker-label helper (Nemotron 3 offline; the helper switches to community-1 by itself if Nemotron 3 fails, and if the whole run breaks the app tries community-1 silently). Only if both fail is the Episode `failed` ("Pod_Convo couldn't find who is speaking."); if the helper itself can't be downloaded, "Pod_Convo couldn't download its speaker-label helper." (or it waits for the internet). Then the Transcript is rebuilt from the words in `raw/speech-to-text.json`:
- each word gets the Speaker who talks most during it; a word in no turn takes the nearest one; 1–2 words flipped to another Speaker in the middle of a sentence go back (a short reply like "Yeah." stays);
- at most 8 Speakers; one with under 1 min of talk (or under 5% of all talk, for short Episodes) is merged into the nearest Speaker; Speakers are numbered `S1`, `S2`… in the order they first speak;
- clean-up, fixed rules, words never reworded and each kept word keeps its own time: fillers (`um, uh, uhm, er, erm, hmm, mm, mhm`) dropped with the commas and capitals around them fixed; a word said exactly twice in a row merged (not 3+ times, not on-purpose repeats like "no, no", "very, very"); fake full stops and capitals at Cohere's 35 s window edges mended; a Speaker cut off mid-sentence ends with "—" and the next Speaker starts with a capital.

It writes `raw/speaker-labels.json` (the helper's output: `{model, speakers, turns: [{start, end, speaker}], fallback_reason?}`), rewrites `transcript.json` (now with every Speaker in `speakers`) and `transcript.md`, and adds `"speaker_labels": "<model>"` to `models` and `"speakers"` to `timings` in `episode.json`. The Transcript is then **done**: `episode.json` gets `"transcript_done": true` (so `can_cancel` turns `false`). Only once that is saved is the audio file deleted (its `audio` key goes too). Any step that needs the audio and finds it gone (after a quit at the wrong moment, or deleted by hand) downloads it again first.

### `POST /api/episodes`
Add an Episode from a pasted link. Body: `{ "link": "<pasted text>", "long_ok": false }`. Checks the link and fetches metadata only (the app's own yt-dlp, `--skip-download`), which takes a few seconds.

| Status | Body | Meaning |
|---|---|---|
| `201` | `{ "episode": <Episode card> }` | Added. Its folder, `episode.json`, `episode.md` and `thumbnail.jpg` now exist. |
| `200` | `{ "episode": <Episode card>, "already": true }` | Same video id is already in the library. Nothing was made. |
| `409` | `{ "confirm": "This is 10 h long and will take a while. Add anyway?" }` | Over 6 h. Nothing was made. Send again with `"long_ok": true` to add it. |
| `422` | `{ "refused": "<one plain sentence>" }` | Can't be added (not YouTube, playlist or channel link, private, removed, members-only, age-gated, live or not out yet). Nothing was made. |

### `GET /api/episodes/{id}`
`{ "episode": <Episode card>, "youtube": <YouTube info> }`, or `404`. The **YouTube info** is the free metadata saved when the Episode was added (it never changes):

```json
{
  "url": "https://www.youtube.com/watch?v=1bR0gtecoHU",
  "upload_date": "2026-11-17",
  "description": "Ali Ghodsi joins the besties.",
  "chapters": [ { "start": 0.0, "title": "Intro" } ]
}
```

`upload_date` is `null` when YouTube didn't say. `chapters` is `[]` when the video has none.

### `GET /api/episodes/{id}/transcript`
The Transcript for the Hub, or `404` if there is no such Episode. Also works **while it is being made**: it then holds what has been heard so far (`done` is `false`) and grows as Make the Transcript goes on. Refetch it when an `episode` event shows its progress moving.

```json
{
  "done": true,
  "speakers": [ { "id": "S1", "name": null, "role": null, "confirmed": false } ],
  "lines": [ { "speaker": "S1", "start": 0.0, "end": 21.4, "text": "Welcome back…" }, … ]
}
```

- `done`: `true` once the Transcript is done: words, Speakers and clean-up (after Find who is speaking). Until then the lines may change.
- `lines`: one per paragraph, in order. Times in seconds. No word times here (they stay in `transcript.json`).
- Before any words: `{ "done": false, "speakers": [], "lines": [] }`.
- A `name` of `null` shows as "Speaker 1", "Speaker 2"… in list order.

### `POST /api/episodes/{id}/retry`
Put a `failed` Episode back in line, **at the end**. It resumes from the step that failed.
- `200` `{ "episode": <Episode card> }` (now `in_line`).
- `409` if the Episode isn't `failed` (or doesn't exist).

### `POST /api/episodes/{id}/cancel`
Stop the Episode's work and move its whole folder to the macOS Trash. Only until the Transcript is done.
- `200` `{}`. An `episode_removed` event follows.
- `404` no such Episode. `409` its Transcript is done (`can_cancel` is `false`).

### `GET /api/windows`
How many app windows are open (one live-updates stream each).

```json
{ "windows": 1 }
```

The launcher opens a new window only when it is `0`; otherwise it brings the open one to the front itself (AppleScript to Chrome or Edge).

### `POST /api/code`
A one-time opening code, good for 60 s, for the launcher's new window.

```json
{ "code": "<code>" }
```

### `GET /api/problems`
App-wide problems, to show as a banner on every page until they go away.

```json
{ "problems": [ { "id": "ytdlp_update", "message": "Pod_Convo couldn't update its YouTube downloader.", "advice": "Downloads may fail until it can. It tries again by itself.", "details": "<raw text>" } ] }
```

Today the only one is a failed yt-dlp update. yt-dlp updates silently at start (at most once a day, or always if the last update failed) and after every failed download. A failed update is saved in `settings.json`, so the problem stays across restarts until a good update clears it.

### `GET /api/episodes/{id}/thumbnail.jpg`
The Episode's saved thumbnail (`image/jpeg`), or `404`.
