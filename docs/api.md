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
| `chat` | `{ "episode": "<video id>", "chat": <Chat> }` | A Chat changed: a question was asked, or an answer was saved. |
| `chat_gone` | `{ "episode": "<video id>", "chat": "<Chat id>" }` | A Chat was deleted. |
| `chat_draft` | `{ "episode": "<video id>", "chat": "<Chat id>", "status": "Writing…", "text": "<all of the answer so far>" }` | The answer being written moved on. `text` is the whole answer so far, not just the new words (without its closing list of moments). |
| `kept` | `{ "episode": "<video id>", "kept": [ <Kept answer>, … ] }` | An answer was kept or let go, or Speaker names changed. The full list, newest first. |
| `best_model` | `<Best model>` (see `GET /api/settings`) | The Best Transcript model's download moved on, finished or failed. |
| `models` | `<Models>` (see `GET /api/setup`) | The models download moved on, finished or failed. |
| `speakers` | `{ "episode": "<video id>", "speakers": [ <Speaker>, … ] }` | Speaker names changed (guessed by the AI, renamed or merged). Fetch the Transcript (a merge changes its lines too) and the Summary again. Each Chat of the Episode also comes again as a `chat` event. |

Each open stream counts as one open window. The server quits itself after 30 min with no stream open, no Episode in line, working or waiting (also waiting for a usage limit to lift; not waiting for sign-in or an AI), and no models downloading.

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
  "waiting_for_ai": null,
  "can_cancel": true,
  "warning": null,
  "added": "2026-12-11T15:02:10+00:00",
  "opened": null,
  "ready_at": null,
  "show_url": "https://www.youtube.com/channel/UCESLZhusAkFfsNsApnjF_Cg",
  "new": false
}
```

- `duration` is in seconds.
- `status`: `in_line` (waiting its turn) · `working` · `waiting` (for internet, or with `note` "Waiting for models…" for the models; carries on by itself) · `waiting_ai` (Speaker names or the Summary wait for an AI; carries on by itself) · `failed` · `ready` (every step is done).
- `step`: the step it is on, failed at or waits at: `audio` (Get the audio), then `transcript`, `speakers`, `names` (guessing Speaker names, behind the scenes), `summary`. `null` before the first step.
- `progress`: 0–100 while `working`, else `null`.
- `note`: while `working`, words to show instead of the step's own, else `null`. Today only `"Downloading the speech model"` (first use of a speech-to-text model; `progress` is then the download's %). While `waiting`: `"Waiting for models…"` (Make the Transcript and Find who is speaking wait until the models are all downloaded; see `GET /api/setup`), or `null` (waiting for internet).
- `steps_done`: the steps finished so far, in order. Saved in `episode.json`, so after a restart the Episode resumes from the next one.
- `error`: when `failed`, `{ "message": "YouTube blocked the download.", "advice": "Wait a bit, then Retry.", "details": "<raw yt-dlp text>" }`, else `null`.
- `waiting_for_ai`: when `waiting_ai`, `{ "reason": "no_ai" | "signed_out" | "usage_limit", "details": "<the CLI's own words>", "resets_at": <Unix seconds> | null, "since": <Unix seconds>, "ai": "claude" | "codex" | null }`, else `null`. `no_ai`: the Default AI isn't installed (no AI set up). `ai`: the AI it waits for. `resets_at`: when a usage limit lifts, if the CLI said.
- `can_cancel`: `true` until the Transcript is done.
- `warning` is one line to show on the card, or `null` (e.g. "Made for English. This Transcript may be rough.").
- `added`: when it was pasted (ISO time, UTC). `opened`: when its Hub was last opened (see `POST /api/episodes/{id}/opened`), or `null` if never.
- `show_url`: the Show on YouTube (Home's **More from ‹Show›** tile), or `null` if YouTube didn't say.
- `ready_at`: when it last became `ready` (ISO time, UTC), or `null`. An `opened` before it (the Hub opened while the Episode was still being made) doesn't count as opened since it was ready: Home still shows it in **Ready for you**. A Rewrite of an older Episode that has no `ready_at` fills it in (it was ready).
- `new`: it became `ready` while no app window was open, and hasn't been opened since then (Home shows **New**). The line saves `ready_at` and `finished_away` in `episode.json` when an Episode becomes ready.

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

Guess Speaker names (`names`, spec §6.5) runs right after, behind the scenes: one AI job with the Default AI (the user's own `claude` or `codex`), run exactly like a Chat's (same flags, clean room, no API keys; see Chat) but for one question only, then closed. It is given the YouTube title, channel and description plus the first 10 min of the Transcript (`[hh:mm:ss] S1: <text>` per line) and answers JSON: `{"speakers": [{"id": "S1", "name": "…" | null, "role": "host" | "guest" | null}]}`. A Speaker it isn't sure of gets `null` and stays "Speaker N". The AI never merges Speakers: if it gives two the same name, only the first gets it and the other stays "Speaker N" until the user decides. It sets `name` and `role` in `transcript.json` (still `confirmed: false`), rewrites `transcript.md`, adds `"speaker_names": "<AI id>"` to `models` and sends a `speakers` event. It **never fails the Episode**: with a reply it can't read, or after 3 min, names just stay "Speaker 1", "Speaker 2"… If the user already named the Speakers, it does nothing.

**Waiting for an AI** (spec §4 No AI yet): with no AI set up, the Default AI signed out, or at its usage limit, Guess Speaker names (and so the Summary behind it) or Write the Summary **waits**: the Episode gets `status: "waiting_ai"` with `waiting_for_ai`, and the line moves on to the next Episode (the Transcript is already done, so Chat works). Meanwhile names stay "Speaker N" and the user can still name them with Edit. It carries on by itself: the line looks again every 30 s at most (asking the Default AI whether it is signed in at most once a minute; a usage limit only once `resets_at` has passed, or 30 min if it didn't say), and at once whenever `GET /api/<ai>/sign-in` finds that AI signed in (the web app checks on window focus and after **Sign in**). The Episode then goes back in line in its old place.

Write the Summary (`summary`, spec §6.6) runs after the names: one AI job, run like the names job, with up to 10 min. The same job finds the **Ad breaks**. Just before it (so also on each Rewrite and Retry) the app fetches SponsorBlock's `sponsor` and `selfpromo` segments for the video, once, never polling: `GET https://sponsor.ajay.app/api/skipSegments/<first 5 hex chars of sha256(video id)>?categories=["sponsor","selfpromo"]` (the privacy endpoint: SponsorBlock can't tell which video it was; the app keeps only that video's segments). No segments, a 404 or no answer just means no hints, never "no ads". The AI is told the prompt (`summary-prompt.md` in the settings folder if it exists, else the default that ships with the app in `src/pod_convo/summary-prompt.md`) followed by a fixed format, so the prompt can change how it writes but never which parts exist. It is asked with the YouTube title, channel, description and chapters (hints only), the SponsorBlock segments (`[00:12:20]–[00:14:47] sponsor`, hints only), the stretches the user said are **Not an ad** (if any, "treat them as normal talk"), the Speakers (`S2 = Paul Christiano (guest)`), then the whole Transcript, one `[hh:mm:ss] S1: <text>` per line. It answers JSON:

```json
{ "theme": "…",
  "key_points": [ { "text": "…", "at": "00:06:12" } ],
  "topics": [ { "at": "00:00:00", "title": "…", "gist": "…" } ],
  "guests": [ { "speaker": "S2", "name": "…", "bio": "…" } ],
  "mentioned": [ { "name": "…", "kind": "Book", "note": "…", "url": "…" | null, "at": "00:08:44" | null, "own_work": true } ],
  "quotes": [ { "text": "…", "at": "00:19:02" } ],
  "starters": [ "…", "…", "…" ],
  "ad_breaks": [ { "from": "00:12:20", "to": "00:14:31" } ] }
```

`ad_breaks`: paid ads and the Show plugging itself (Patreon, merch, "subscribe"); a guest's own work is not an ad. `from` and `to` are the times of its first and last Transcript line.

`starters` are the 3 **Starter questions** for this Episode (spec §6.6): saved with the Summary, not shown in the Summary tab, shown in every empty Chat.

The app checks it (spec §6.6 Time links):
- Every `at` must be a Transcript line's time; the app turns it into that line's start and Speaker. A Key point or Topic whose time points at no line, a missing part, an empty Theme, no Topic or fewer than 3 Starter questions (each non-empty) is **bad output**. More are cut to 6 Key points, 5 Best quotes and 3 Starter questions.
- An **Ad break** becomes whole Transcript lines: from the start of the line `from` points at to the end of the line `to` points at (or the next line's start, if that comes first). One that points at nothing, overlaps an earlier one or overlaps a stretch the user said is Not an ad is dropped (so Not an ad sticks across Rewrites). Missing `ad_breaks`: none.
- **Nothing from an Ad break** is kept: a Key point, Best quote or Mentioned item whose line starts inside one is dropped; a Topic that starts inside one starts at the first line after it instead (or is dropped). Fewer than 4 Key points left is bad output.
- A Best quote is kept only if it is said **word for word** (case and punctuation aside) in one Transcript line and in the raw speech-to-text output (`raw/speech-to-text.json`), ignoring only what clean-up removed (fillers like "uh" and "um", and a word said twice in a row), and runs at most 3 sentences; its time and Speaker are that line's, even if the AI gave another time. It is saved **as said, before clean-up**: the raw words of that stretch, fillers, stutters and their own punctuation included ("We hand them the, um, keys…"), not as the AI or the Transcript wrote it. Fewer than 3 left after the checks (word for word, at most 3 sentences, outside the Ad breaks) is bad output.
- A Mentioned `url` is kept only if that URL is written in the YouTube description (scheme, `www.`, case and a trailing `/` aside), and is saved as the description writes it; otherwise the item stays, as plain text. A Mentioned time that points at nothing is dropped (the item stays, with no time). The guest's own work goes first.
- A guest who is the host (`role: "host"`) is dropped; no guests hides the Guest bio part.

Bad output is tried once more without a word. If that is bad too, the Episode is `failed` at `summary` with "The Summary didn't come out right." / "Press Retry to write it again." (`details`: why, and both replies), and Retry writes it again. A try that broke another way is retried the same way, and the message says what happened to the last one: "Claude stopped before the Summary was done." (it crashed), "Claude took too long to write the Summary." (no answer in 10 min; `POD_CONVO_SUMMARY_SECONDS` changes that), "Claude couldn't write the Summary." (it answered with an error). A Transcript too big for the AI fails at once: "This Transcript is too big for Claude." / "Pick a model with more room in Settings › AI, or another AI, then Retry." Debug only: `POD_CONVO_FAIL_SUMMARY=1` makes every Summary fail as bad output (no AI is asked). Signed out or a usage limit mid-way: it waits (above). Otherwise it writes `summary.json` (below) and `summary.md` (the readable twin: each part as a heading, time links as YouTube links at that second; rewritten whenever Speaker names change), and adds `"summary": "<AI id>"` to `models` (and `"ai"` to `summary.json`) and `"summary"` to `timings`.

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

### `POST /api/episodes/{id}/opened`
The Hub was opened (the web app also calls it when the Episode turns `ready` while its Hub is open): saves the time as `opened` in `episode.json` (so Home can show **Pick up where you left off**, "Opened today", and drop **New**). `200` `{ "episode": <Episode card> }`, and an `episode` event. `404` no such Episode.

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
- A **Speaker**: `{ "id": "S2", "name": "Paul Christiano" | null, "role": "host" | "guest" | null, "confirmed": false }`. A `name` of `null` shows as "Speaker 2" for `S2` (the number in its id, so it never changes when another Speaker is merged away). `confirmed`: the user pressed **Looks right** or saved an **Edit**; while some names are guessed and not confirmed, the Hub shows the "Speaker names guessed by AI" bar.

### `GET /api/search?q=<words>`
Search (⌘K, spec §14.2). An Episode is found when its title and Show together hold every word in `q` (any case, any order), or when one of its Transcript lines does. Results are grouped by Episode: those whose title or Show match first, then those whose Transcript says it most.

```json
{
  "episodes": [
    {
      "id": "SyHM5hNPAEo", "title": "AIs might overthrow…", "show": "Dwarkesh Patel", "duration": 5926,
      "lines": [ { "start": 41.0, "speaker": "Paul Christiano", "text": "Honestly, I think it looks pretty boring." } ],
      "more": 0
    }
  ]
}
```

- `lines`: the Transcript lines that hold every word, in order, at most 20; `more` counts the rest. Empty when only the title or Show matched. `speaker` is the Speaker's name as it is now ("Speaker 2" if unnamed).
- Works on a Transcript still being made (what has been heard so far).
- Empty or blank `q`: `{ "episodes": [] }`.

### `GET /api/episodes/{id}/summary`
The Episode's Summary and its older versions, `{ "summary": <Summary> | null, "older": [ <Older version>, … ] }` (`null` and `[]` until it is written), or `404`. `summary.json` saves Speaker ids, never names; this endpoint adds each one's name as it is now, so a rename shows at once (the web app fetches it again on each `speakers` event).

```json
{
  "written": "2026-12-04T10:00:00+00:00",
  "ai": "claude",
  "theme": "…",
  "key_points": [ { "text": "…", "time": 372.0, "speaker_id": "S2", "speaker": "Paul Christiano", "quote": "<that line's first sentence>" } ],
  "topics": [ { "start": 0.0, "end": 1120.0, "title": "Intro", "gist": "…" } ],
  "guests": [ { "speaker_id": "S2", "name": "Paul Christiano", "bio": "…" } ],
  "mentioned": [ { "name": "…", "kind": "Book", "note": "…", "url": "https://…" | null, "time": 524.0 | null, "own_work": false } ],
  "quotes": [ { "text": "…", "time": 1142.0, "speaker_id": "S2", "speaker": "Paul Christiano" } ],
  "starters": [ "Why would a takeover look boring at first?", "…", "…" ],
  "ad_breaks": [ { "start": 740.0, "end": 851.5 } ]
}
```

An **Older version**, the one current most recently first (at most 2): `{ "version": "2026-12-04-10-00-00", "written": "…", "ai": "claude", "theme": "…" }`. `version` names it for **switch**.

- A Topic ends where the next one starts; the last one where the Transcript ends.
- `guests[].name`: the Speaker's name as it is now, else the AI's name for them. `speaker_id` is `null` for a guest who doesn't speak. `[]`: no guest.
- `ad_breaks`: in seconds, in order, as whole Transcript lines; the Hub folds the lines that start inside one into a grey bar and shows it as a grey "Ad" block in the Topic timeline. Those the user said are Not an ad are left out here (`summary.json` keeps the AI's own list).
- `summary.json` has the same shape without `speaker` (and with the AI's guest names). `written` is an ISO time. `summary.md` ends with the Starter questions.
- Older versions live in `old-summaries/` in the Episode folder, each a `<version>.json` + `.md` pair of the same shape, plus `retired`: when it stopped being the current one. Speaker renames rewrite their `.md` too.

### `POST /api/episodes/{id}/summary/rewrite`
**Rewrite** (spec §6.6): Write the Summary runs again with the current prompt, at the end of the line (Episodes go one at a time), and makes new Starter questions. The Episode goes `in_line` with `step: "summary"` and `summary` leaves `steps_done`; it then works, waits for an AI or fails exactly like the first Summary, and meanwhile the current Summary still shows. When the new one is saved, the one it replaces moves into `old-summaries/`; only the 2 older versions that were current most recently are kept, so a 4th Summary deletes one (picking the oldest and then rewriting keeps the one just picked).
- `200` `{ "episode": <Episode card> }`. `404` no such Episode. `409` the Episode isn't `ready` (still working, waiting or failed).

### `POST /api/episodes/{id}/summary/switch`
**Older versions**: the picked one becomes the current Summary (its Starter questions too); the current one takes its place in `old-summaries/`. `summary.md` is rewritten. Body: `{ "version": "<version>" }`.
- `200` `{ "summary": <Summary>, "older": [ <Older version>, … ] }`. `404` no such Episode or version. `409` the Summary is being written (`step: "summary"` and `in_line`, `working` or `waiting`). A Rewrite that failed or waits for an AI doesn't block it.

### `POST /api/episodes/{id}/ad-breaks/not-an-ad`
**Not an ad** (spec §9 Transcript tab): the current Summary's Ad break that starts at `start` turns back into normal talk. Body: `{ "start": 740.0 }` (its `start` as the Summary gives it). It is saved in `transcript.json` as `"not_ads": [ { "start": 740.0, "end": 851.5 } ]` (and `transcript.md` is rewritten), so it holds for every Summary version and sticks across Rewrites: the AI is told these stretches are normal talk, and any Ad break it gives over one is dropped. New Chat helpers no longer see it marked. The Summary itself is not rewritten; the Hub offers **Rewrite Summary**. Users cannot mark new ads.
- `200` `{ "summary": <Summary>, "older": [ <Older version>, … ] }`. `404` no such Episode, no Summary, or no Ad break starts there.

### `POST /api/episodes/{id}/speakers`
**Looks right** or a saved **Edit** of the Speaker names (spec §6.5). Body: `{ "names": { "S2": "Paul Christiano", … }, "seen": { "S1": "Dwarkesh Patel", "S2": null, … } }`: only the Speakers listed in `names` change; `""` or `null` makes one "Speaker N" again; `{ "names": {} }` (Looks right) changes no name. The web app sends only the names the user changed, so a guess that lands while Edit is open is kept. `seen` (optional) is the names the user was looking at (`null`: "Speaker N"): afterwards the Speakers they changed, and those still named as they saw them, are `confirmed`, so a guess that landed meanwhile isn't confirmed unseen. Without `seen`, every Speaker is `confirmed`. If it fails, the Hub says "Pod_Convo couldn't save the names. Try again." and keeps the form open.
- **Same name = merge** (any case, spaces trimmed): the later Speaker goes into the first one with that name. Its lines get the first one's id (turn boundaries never move), it leaves the `speakers` list, and `transcript.json` keeps `"merged": { "S3": "S2" }` so saved answers that point at `S3` show the name of `S2`.
- A rename changes one spot, the Speaker list in `transcript.json`; then `transcript.md`, `summary.md` and `kept.md` are rewritten, Chat, Kept answers and the Summary show the new names from the API at once, and each Chat's AI is told with its next question. (`claude --resume` keeps a session's first system prompt, so the change goes in the message: the text sent to the CLI starts with `(Speaker names changed: "Paul Christiano" is now "Paul F. Christiano". The Transcript above still has the old names; use the new ones from now on.)` and a blank line, only when names changed since that Chat's AI last heard them. The note is not saved in the Chat's messages.)
- `200` `{ "speakers": [ <Speaker>, … ] }`, then a `speakers` event. `404` no such Episode. `409` the Transcript isn't done. `422` a Speaker id that isn't there.

### Chat

The AI the Chat started with answers: the user's own `claude` (below) or `codex` (see **Codex**, after this list). With `claude`, the AI answers, grounded in the Episode's Transcript (spec §8). The app runs it in JSON mode, speaking the CLI's stream-json protocol itself (not through the Agent SDK, whose wheels bundle a second ~140 MB `claude`): `claude -p --input-format stream-json --output-format stream-json --verbose --include-partial-messages --tools "" --setting-sources "" --strict-mcp-config --disable-slash-commands --append-system-prompt-file <file>`, plus `--resume <session id>` when the Chat already has a session.
- **One helper process per open Chat.** Follow-up questions go to the same one and queue up in order. It is stopped after **10 min** with nothing to do (and when the server stops); the next question starts it again with `--resume`. If resuming fails (the CLI no longer has that session), it starts a new session instead, from the Chat's Recap (brought up to date first: the system prompt says "This Chat goes on from an earlier session that was lost…"). `POD_CONVO_CHAT_IDLE_SECONDS` changes the 10 min (for trying it out).
- **Signed out:** the startup reply to `initialize` says `account.tokenSource: "none"` (see `GET /api/claude/sign-in`). Mid-chat, an answer that comes back `is_error` after an `authentication_failed` (or a 401, or with words like "Please run /login" or "OAuth token has expired": an expired login still looks signed in at startup) is saved as an error with `kind: "signed_out"`; the helper is then stopped, so the next question sees the new login.
- **Usage limit:** an answer that comes back `is_error` after a `rate_limit` (or a `rate_limit_event` with `status: "rejected"`) is saved as an error with `kind: "usage_limit"`: "Claude hit its usage limit. It resets at 4 pm." (the time from the event's `resetsAt`). Nothing is asked again by itself.
- **System prompt:** how to answer, the current Summary as plain text (Theme, Key points, Topic timeline, guests, Mentioned, each with its `[hh:mm:ss]`; left out if there is none yet or it is damaged), then the whole Transcript, one line per paragraph: `[hh:mm:ss] <Speaker name>: <text>` (unnamed Speakers are "Speaker 1", "Speaker 2"…). The current Summary's Ad breaks (less the Not an ad ones) are marked with a `[Ad break starts]` line before and `[Ad break ends]` after, and the AI is told to skip them unless the user asks about ads or sponsors. A Chat started with Ask about this is also told its Topic: `This Chat is about the Topic "<title>", from [hh:mm:ss] to [hh:mm:ss]. …`. Then the **Recaps** of the Episode's other Chats (never another Episode's), `- "<Chat name>": <Recap>`, so the AI can say "we covered that in ‹Chat›"; a Chat from Start fresh Chat is also told the Chat it continues and its Recap. A session that is already going (or resumed) keeps its first system prompt, so a Recap written since is told at the start of its next question, like a rename. A question asked while the AI is writing another Chat's Recap waits for it (up to 90 s; status "Reading your other Chats…"); a Recap still waiting for its own Chat's answer isn't waited for (the AI hears of it in a later question). With no Recap of the Chat it continues (it failed, or is slow), a fresh Chat's AI is given that Chat itself (its last 20,000 characters). Written to `<settings folder>/ai-room/<Chat id>.md` each time the helper starts.
- **Recaps** (spec §9): when the user leaves a Chat (`POST …/leave`) that changed since its last Recap, the AI writes a new one in the background (a one-shot job with the Chat's own AI, `claude` or a Codex `ephemeral` thread, same clean room, after any answer being written): a few lines on what was asked and found, with key `[hh:mm:ss]` times, checked like an answer's (a time that points at nothing is dropped). Leaving again while it is being written writes another one after it, so the latest messages go in. Saved in the Chat file (`recap`, and `recap_upto`: how many messages it covers) and at the top of its `.md`, then sent as a `chat` event.
- **Context** (spec §8): each answer's `result` says how full the session is (its last API call's input, cache and output tokens) and how much the AI can hold (`modelUsage.*.contextWindow`); saved as the Chat's `context`. A `compact_boundary` message on the way marks the answer `compacted`. `POD_CONVO_FRESH_AT_PERCENT` changes the 80% at which Start fresh Chat is offered (for trying it out).
- **Time links** (spec §6.6): the AI cites a Transcript line by its time, `[hh:mm:ss]` (also read: `[h:mm:ss]`; `[mm:ss]`, in whichever hour is nearest the answer's full times and checked moments, else the first hour; a stray 4-part `[00:hh:mm:ss]` or `[hh:mm:ss:ff]`; a range as its start), and ends with `Moments:` and 2–4 lines of `[hh:mm:ss] "<quote>"`. When the answer is saved the app checks them: each citation becomes the start of the line it points at (the line starting in that second, else the one being said then), written back as `[hh:mm:ss]`; one that points at nothing is **dropped** from the text. A full `[hh:mm:ss]` no line starts at, when a line starts at that minute and second in another hour, goes to that line (the AI copies a line's own time, so it got the hour wrong). A moment counts only if its quote is really in the Transcript, word for word (case and punctuation aside); it goes to the line that holds it (the nearest to the cited time if several do), and the same cited time in the text moves with it, which puts right a time with a wrong hour. The `Moments:` list never shows in the text or the draft.
- **No tools, clean room:** `--tools ""`; `--setting-sources ""` and `--strict-mcp-config` keep out the user's settings, hooks, plugins and MCP servers; `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` and `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` keep out every CLAUDE.md and auto-memory. It runs in the empty folder `<settings folder>/ai-room/`.
- **Billing:** `ANTHROPIC_API_KEY`, `CODEX_API_KEY` and `OPENAI_API_KEY` are removed from its environment, so it always uses the user's login.
- `claude` is found on `PATH`, else in `~/.local/bin`, `~/.claude/local`, `/opt/homebrew/bin`, `/usr/local/bin`.

**Codex** (spec §8): **one shared** `codex app-server` (JSON-RPC, one JSON per line on stdin/stdout) for every Codex Chat, Recap, Speaker-names and Summary job. It starts when first needed and stops ~60 s after the last one lets go (an idle Chat lets go after its 10 min; `POD_CONVO_CODEX_LINGER_SECONDS` changes the 60 s). It runs in `<settings folder>/ai-room/codex/`.
- **Each Chat is a thread** on it: `account/read` always first, then `thread/start` (or `thread/resume` with the Chat's thread id) with `approvalPolicy: "never"`, `sandbox: "read-only"` (no network), `cwd` = the Episode folder, and the system prompt above as `developerInstructions`; then one `turn/start` per question. The answer streams from `item/agentMessage/delta` (commentary left out); `thread/tokenUsage/updated` gives `context` (`last.totalTokens` of `modelContextWindow`); `thread/compacted` marks it `compacted`. One-shot jobs use an `ephemeral` thread. A failed `thread/resume` starts a new thread from the Recap, like `claude`.
- **Stop:** `turn/interrupt`; still going a few seconds later, or **Force stop**: the app stops waiting for it (the shared app-server is never killed for one Chat).
- **Signed out:** `account/read` gives `account: null` (no thread is started; the answer is an error with `kind: "signed_out"`), or a turn fails with a 401 / `unauthorized`. **Usage limit:** a turn fails with `usageLimitExceeded`; it resets at the `resetsAt` of the full window in the last `account/rateLimits/updated`.
- **Clean room:** the user's own login (their `CODEX_HOME`), but for this app-server only: `--disable` hooks, plugins, remote_plugin, apps, memories, browser_use, computer_use, image_generation, goals, multi_agent, tool_suggest, skill_search and in_app_browser; `-c notify=[]`, `-c project_doc_max_bytes=0` (no AGENTS.md), `-c web_search="disabled"`, and `-c mcp_servers.<name>.enabled=false` for each MCP server in the user's `config.toml` (only read, never written). The same API keys are removed from its environment.
- `codex` is found on `PATH`, else in `~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`.

Saved in the Episode folder as `chats/<start time> <name>.json` (start time `YYYY-MM-DD HH-MM-SS`, local; ` 2`, ` 3`… added if that file is taken) plus a `.md` twin, renamed with the Chat, where `[hh:mm:ss]` in answers link to YouTube at that second. The JSON:

```json
{ "id": "a1b2c3d4e5f6", "name": "Who is the guest?", "ai": "claude", "session_id": "<claude session id>",
  "started": "2026-12-11T10:59:55.123-05:00", "continued_from": { "id": "f0e1d2c3b4a5", "name": "His odds" },
  "recap": "They covered why Paul avoids a single number [00:41:10]…", "recap_upto": 6,
  "topic": { "title": "What “takeover” actually means", "start": 221.0, "end": 965.0 },
  "names": { "S1": "Dwarkesh Patel", "S2": "Paul Christiano" }, "recaps_heard": { "f0e1d2c3b4a5": { "name": "His odds", "recap": "…" } },
  "context": { "used": 182000, "size": 1000000, "start": 150000 },
  "messages": [ { "role": "user", "text": "Who is the guest?", "at": "…" }, { "role": "ai", "text": "…", "at": "…" } ] }
```

`names`: the Speaker names this Chat's AI last heard (in its system prompt or a rename note), saved whenever its session is, so the next question can tell it what changed since. `recaps_heard`: the same for the other Chats' Recaps (Chat id → `{ "name", "recap" }`; older files: name → Recap). `continued_from`: the Chat it was started from with Start fresh Chat, else `null`; its `name` follows a rename of that Chat, and `"gone": true` is added once that Chat is deleted (the `.md` then says "(deleted)"). `context`: tokens its session holds now (`used`), can hold (`size`), and held after its first answer (`start`, mostly the Transcript); missing until it answered. `topic`: only in a Chat started with Ask about this. `ai`: the AI it started with; it keeps it. `started` has milliseconds (older Chats: seconds).

A **Chat** as the API gives it:

```json
{ "id": "a1b2c3d4e5f6", "name": "Who is the guest?", "ai": "claude", "started": "2026-12-11T10:59:55-05:00",
  "messages": [ … ], "answering": true, "draft": { "status": "Writing…", "text": "Paul Christiano, who…" },
  "queued": [ "And what would change his mind?" ], "recap": null, "topic": null, "continued_from": null,
  "context": { "used": 182000, "size": 1000000, "start": 150000, "fresh_at": 0.8 } }
```

- `name`: the first question, the Topic's title (Ask about this), or what the user renamed it to.
- `recap`: a few lines about this Chat, shown on hover in the Chat menu; `null` until written. `topic`, `continued_from`: as in the file, else `null`.
- `context`: as in the file (`{ "used": 0, "size": null }` until it answered) plus `fresh_at`, the share at which Start fresh Chat is offered (0.8). The context ring: "Context X of Y tokens, N% used", red from 90%. If `start` is 70% or more of `size` in any of the Episode's Chats, the Chat warns that the Transcript alone nearly fills the AI.
- An answer may have `"compacted": true`: the CLI compacted the session on the way (a "Context compacted" line shows).
- `messages`: in order. An answer has `links` (one per Transcript line it cites, in order: `{ "time": 1120.4, "speaker_id": "S2", "speaker": "Paul", "quote": "<short quote>" }`, `time` is the line's start in seconds, `quote` the AI's checked quote for that line or the line's first sentence; files keep only `speaker_id`, and the API adds `speaker`, the Speaker's name as it is now, so a rename shows everywhere) and `moments` (2–4 of the same shape, for the cards under it: the AI's checked moments, topped up from `links`; fewer if it cites fewer lines). An answer may also have `"stopped": true` (cut short by Stop; `text` is what came before) or `"error": { "message", "advice", "details", "kind"? }` (it broke; show it inline). `kind` is `"signed_out"`, `"usage_limit"` or `"too_big"` (the Transcript doesn't fit in the AI's room: "This Transcript is too big for Claude.") when it's one of those. The web app shows one button with it: **Sign in** (`signed_out`), **Open Settings** (`too_big`), none (`usage_limit`), else **Retry** (ask the question again).
- `queued`: follow-ups asked while an answer was being written. They wait their turn (no steering) and go into `messages` only when it comes, so each answer always sits right after its own question.
- `answering`: a question is waiting for its answer. `draft`: the answer being written right now (`status` is one quiet line: "Opening Claude…", "Reading the Transcript…", "Writing…"), else `null`.

#### `GET /api/episodes/{id}/chats`
`{ "chats": [ <Chat>, … ] }`, newest first. `404` no such Episode.

#### `POST /api/episodes/{id}/chats`
Start a Chat with its first question. Body: `{ "text": "Who is the guest?", "ai": "claude", "topic": { "title": "…", "start": 221.0, "end": 965.0 }, "continued_from": "<Chat id>" }`; `ai` (one of `GET /api/ais`; left out: the Default AI), `topic` (Ask about this: the Chat is named after it and its AI gets its time range) and `continued_from` (Start fresh Chat: it keeps that Chat's AI, and its AI starts from that Chat's Recap, brought up to date first; that Chat stays usable) are optional. `201` `{ "chat": <Chat> }` with the question saved; the answer follows as `chat_draft` events, then a `chat` event. `409` the Transcript isn't done (Chat is locked). `404` no such Episode, or no such `continued_from` Chat. `422` empty question, or an `ai` that isn't set up.

#### `PATCH /api/episodes/{id}/chats/{chat}`
Rename a Chat. Body: `{ "name": "His odds" }`. Its two files are renamed (`<start time> <new name>.json` / `.md`), and Kept answers from it say the new name. `200` `{ "chat": <Chat> }`, and a `chat` event. `404` no such Episode or Chat. `422` empty name.

#### `DELETE /api/episodes/{id}/chats/{chat}`
Delete a Chat: its two files go to the macOS Trash and its helper stops (an answer being written ends there). If that fails, the web app says "Pod_Convo couldn't delete this Chat." and the Chat stays. Its Kept answers stay (they are copies). `200` `{}`, and a `chat_gone` event. `404` no such Episode or Chat.

#### `GET /api/ais`
The AIs set up for Chats (today: Claude when `claude` is found, Codex when `codex` is) and the Default AI among them (`default_ai` in settings.json if that one is set up, else the first; `null` if none is). `200` `{ "ais": [ { "id": "claude", "name": "Claude (my login)" }, { "id": "codex", "name": "Codex (my login)" } ], "default": "claude" }`.

#### `POST /api/episodes/{id}/chats/{chat}/messages`
Ask a follow-up in a Chat. Body: `{ "text": "…" }`. `202` `{ "chat": <Chat> }`. If an answer is being written, the question goes in `queued` until that answer ends. Same errors as above (`404` also for no such Chat).

#### `POST /api/episodes/{id}/chats/{chat}/leave`
The user left this Chat (picked another, started a new one, left the Hub or closed the window). If it changed since its last Recap, the AI writes a new one in the background; a `chat` event follows. `202` `{}`. `404` no such Episode or Chat.

#### `POST /api/episodes/{id}/chats/{chat}/stop`
Stop the answer being written, with the CLI's own interrupt. If it is still going 5 s later, the helper is killed (Codex: the app stops waiting for it; the shared app-server is never killed for one Chat). The words so far are saved, marked `stopped`, and the next question starts a new helper with `--resume`. Body (optional): `{ "force": true }` is **Force stop**: kill the helper now. `200` `{}`. `404` no such Episode or Chat.

#### `GET /api/{ai}/sign-in`
Is that AI (`claude` or `codex`) signed in? `claude` is started like a helper (same flags, same environment) and asked only for its startup reply (`initialize`); `codex`: `account/read` on the shared app-server (`account: null` = signed out). No question is sent. `200` `{ "signed_in": true | false | null, "installed": true | false, "install_command": "curl -fsSL https://claude.ai/install.sh | bash" }` (`signed_in` `null`: not installed, or it didn't say; `install_command`: the AI's official one-line install, which the web app shows with Copy and **Check again** when it isn't installed; the app never runs it). When it is `true`, Speaker names and Summaries waiting for that AI's sign-in carry on at once. `404` no such AI.

#### `POST /api/{ai}/sign-in`
**Sign in**: opens a macOS Terminal window running the real `claude auth login` (with the same `CLAUDE_CONFIG_DIR`, if one is set) or `codex login` (with the same `CODEX_HOME`, if one is set). Never our own login screen. `200` `{}`. `404` no such AI, or it isn't installed.

### Kept answers

A Kept answer is a copy, so it stays even if its Chat is deleted (spec §9 Kept tab). Saved in the Episode folder as `kept.json` (`{ "kept": [ … ] }`, oldest first) plus a `kept.md` twin (newest first, times linked to YouTube at that second, the moments listed, "from ‹Chat›").

```json
{ "id": "f00dfeed1234", "question": "Who is the guest?", "answer": "Paul Christiano [00:18:40].",
  "links": [ <link> ], "moments": [ <link> ], "chat": "a1b2c3d4e5f6", "chat_name": "Who is the guest?",
  "message": 1, "kept": "2026-12-11T11:02:10-05:00" }
```

`message` is the answer's place in its Chat's `messages` (so the Chat can show it as Kept). Its links and moments carry `speaker_id`, and the API adds each Speaker's current name, like a Chat answer.

#### `GET /api/episodes/{id}/kept`
`{ "kept": [ <Kept answer>, … ] }`, newest first. `404` no such Episode.

#### `POST /api/episodes/{id}/kept`
Keep an answer. Body: `{ "chat": "<Chat id>", "message": 1 }`. `201` `{ "kept": <Kept answer> }`; `200` with the same if it was already kept. `404` no such Episode or Chat. `422` that message isn't an answer (a question, or one that broke). A `kept` event follows.

#### `DELETE /api/episodes/{id}/kept/{kept}`
Let a Kept answer go. `200` `{}`. `404` no such Episode or Kept answer. A `kept` event follows.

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
App-wide problems (spec §12), to show as a banner on every page until they go away. Each reads like every error: what happened, what to do, one button, and the raw text for **Show details**.

```json
{ "problems": [ { "id": "disk_full", "message": "Your Mac is almost full.", "advice": "Free up 2 GB and Pod_Convo carries on by itself.", "button": "Check again", "details": "1.2 GB free on the disk that holds /Users/me/Pod_Convo." } ] }
```

`id`, in the order they come:
- `disk_full`: under 2 GB free on the disk that holds the Episode folder. Checked before each Episode; until there is room the whole line pauses (nothing starts) and looks again every minute (`POD_CONVO_DISK_CHECK_SECONDS` changes that), then carries on by itself. Button **Check again**.
- `models`: the model download failed after 3 retries (or broke in another way). Button **Retry**.
- `ytdlp_update`: a failed yt-dlp update. yt-dlp updates silently at start (at most once a day, or always if the last update failed) and after every failed download. A failed update is saved in `settings.json`, so the problem stays across restarts until a good update clears it. Button **Try again**.
- `ai_signed_out` (with `"ai": "claude"` or `"codex"`): Speaker names or Summaries wait for that AI to be signed in. Button **Sign in** (`POST /api/{ai}/sign-in`; the web app then checks `GET /api/{ai}/sign-in` until it is). One per AI.
- `no_ai` (`"ai": null`): they wait for an AI to be set up (none installed). Button **Open Settings**.

A usage limit shows only in the Summary tab, not here. A `problems` event goes out whenever the list changes.

Debug only, for trying the banners: `POD_CONVO_FREE_GB_FILE=<file>` makes the app read how many GB are free from that file (edit it to free up room); `POD_CONVO_FAIL_MODELS=1` makes every model download fail.

### `POST /api/problems/{id}/fix`
A banner's button for `disk_full` (look again now; if there is room the line carries on), `models` (download again) or `ytdlp_update` (update again, in the background). `200` `{ "problems": [ … ] }` as they are now. `404` any other `id` (Sign in and Open Settings have their own calls).

### Setup (spec §4)

#### `GET /api/setup`
The Setup page, shown before Home on the first open only. Asking again is **Check again**: if an AI CLI is found now, Episodes waiting for an AI carry on.
```json
{
  "show": true,
  "models": { "state": "downloading", "percent": 47, "bytes_done": 529000000, "bytes_total": 1125636154,
              "seconds_left": 130, "error": null },
  "ais": [ { "id": "claude", "name": "Claude", "installed": true }, { "id": "codex", "name": "Codex", "installed": false } ],
  "install_command": "curl -fsSL https://claude.ai/install.sh | bash"
}
```
- `show`: `true` until `POST /api/setup/seen`.
- `models` (also `<Models>` in the `models` event and `GET /api/settings`): the models every Episode needs: Cohere Transcribe 2 Nano, the speaker-label helper and its model (Nemotron 3; the helper silently uses community-1 when Nemotron 3 is gated). They start downloading when the server starts, whenever they aren't all here yet (each download resumes; parts already here are quick). `state`: `downloading` · `ready` · `failed` (after 3 retries; `error`: why; a `models` problem shows too). `seconds_left`: a rough guess, or `null`. `settings.json` keeps `models_ready: true` once they are all here.
- `ais`: the AI CLIs looked for. Sign-in is checked with `GET /api/{ai}/sign-in`.
- `install_command`: the official one-line install, shown with **Copy** when no AI CLI is found. The app never runs it.

#### `POST /api/setup/seen`
The Setup page was shown; it never comes back. `200 {}`.

#### `POST /api/models/retry`
Retry after the models download failed (does nothing while downloading or once ready). `200 { "models": <Models> }`.

### Settings

Settings (spec §11) save as soon as they change, in `settings.json` in the settings folder (`~/Library/Application Support/Pod_Convo/`; `POD_CONVO_SETTINGS_DIR` overrides it for development). Keys not changed are kept.

#### `GET /api/settings`
```json
{
  "default_ai": "claude",
  "ais": [
    { "id": "claude", "name": "Claude (my login)", "set_up": true, "model": "recommended",
      "models": [ { "id": "recommended", "name": "Recommended" }, { "id": "opus", "name": "Opus" },
                  { "id": "sonnet", "name": "Sonnet" }, { "id": "haiku", "name": "Haiku" } ] },
    { "id": "codex", "name": "Codex (my login)", "set_up": false, "model": "recommended", "models": [ … ] },
    { "id": "claude_api", "name": "Claude (API key)", "set_up": false, … },
    { "id": "openai_api", "name": "OpenAI (API key)", "set_up": false, … }
  ],
  "transcript_quality": "fast",
  "best_model": { "state": "missing", "percent": null, "error": null },
  "models_download": <Models>,
  "look": "system",
  "episode_folder": "/Users/you/Pod_Convo",
  "episodes": 12,
  "version": "0.1.0"
}
```
- `ais`: all four AIs (spec §8), in this order. `set_up`: usable now (today Claude when `claude` is found, Codex when `codex` is). `default_ai` as in `GET /api/ais` (`null`: none set up).
- `model`: the Model picked for that AI. "Recommended" passes no model, so the AI uses its own default. For Claude the others go to `claude --model <id>` for every new helper (Chats, Recaps, Speaker names, Summaries).
- `best_model`: the Best Transcript model (4.3 GB). `state`: `missing` · `downloading` (`percent` 0–100) · `ready` · `failed` (`error`: why). Picked but not all here when the server starts (it stopped mid-download): the download carries on by itself.
- `models_download`: the models every Episode needs, as `models` in `GET /api/setup`.
- `episodes`: how many Episodes are in the Episode folder.

#### `PATCH /api/settings`
Change any of `default_ai`, `models` (`{ "<AI id>": "<model id>" }`), `transcript_quality` (`fast` · `best`), `look` (`system` · `light` · `dark`). `200` with the settings as `GET` gives them. `422` a value it doesn't have, or a Default AI that isn't set up.

Picking `best` starts downloading the Best model in the background (also again after a failed download: that is Retry); `best_model` events show its progress. The quality only changes Transcripts not yet made.

#### `POST /api/settings/episode-folder`
Move every Episode to a new Episode folder, then use it. Body: `{ "folder": "/Volumes/Big/Pods" }` (a full path; `~` works). Each `<Show>/<Episode>` folder moves as it is. All or nothing: if one can't move, the ones already moved go back and nothing is deleted. On the same disk each folder is renamed. On another disk each is copied; the new folder is saved as the Episode folder first, and only then are the old copies removed. No Chat or Kept answer is written while the Episodes move (they wait, then go to the new folder).
- `200` with the settings as `GET` gives them, plus `left_behind`: the old copies that couldn't be removed afterwards (usually `[]`; the Episodes are all safe in the new folder).
- `409` an Episode is in line or being processed. `422` not a full path, or it is a file. `500` the move failed (`detail` says why; nothing was deleted, the old folder is still used).

#### `GET /api/settings/summary-prompt`
`200` `{ "prompt": "<text>", "edited": false }`. `edited`: the user's own prompt (`summary-prompt.md` in the settings folder) rather than the default.

#### `PUT /api/settings/summary-prompt`
Body: `{ "prompt": "<text>" }`. Writes `summary-prompt.md`; empty, or the default again, deletes it. Changes only new Summaries and Rewrites. `200` as `GET`.

#### `DELETE /api/settings/summary-prompt`
**Reset to default**: deletes `summary-prompt.md`. `200` as `GET` (the default, `edited: false`).

#### `POST /api/log-folder`
**Open log folder**: a Finder window with `server.log` picked (in the settings folder). `200` `{}`.

#### `POST /api/quit`
**Quit Pod_Convo**: the server stops cleanly. `200` `{}`. Open windows then show "Pod_Convo stopped." (the launcher starts it again).

### `GET /api/episodes/{id}/thumbnail.jpg`
The Episode's saved thumbnail (`image/jpeg`), or `404`.
