# Pod_Convo API

The web app talks to the server **only** through the endpoints below. Anything not listed here is not part of the API.

## Safety rules (every request)

- The server listens on `127.0.0.1` only, on one fixed port: **47474** (`POD_CONVO_PORT` overrides it, for development only).
- The `Host` header must be `127.0.0.1:<port>` or `localhost:<port>`.
- If an `Origin` header is sent, it must be `http://127.0.0.1:<port>` or `http://localhost:<port>`.
- Every request except `GET /open` must carry the `pod_convo_token` cookie.
- A request that breaks any rule gets **`403`** with a short plain-text body.

## Endpoints

### `GET /open?token=<token>`
The opening URL. `pod-convo` prints it at start. The token is new each time the server starts.
- Right token: sets the `pod_convo_token` cookie (HttpOnly, SameSite=Strict) and redirects (`303`) to `/`.
- Wrong or missing token: `403`.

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
  "status": "in_line",
  "warning": null
}
```

`duration` is in seconds. `warning` is one line to show on the card, or `null` (e.g. "Made for English. This Transcript may be rough.").

### `POST /api/episodes`
Add an Episode from a pasted link. Body: `{ "link": "<pasted text>", "long_ok": false }`. Checks the link and fetches metadata only (the app's own yt-dlp, `--skip-download`), which takes a few seconds.

| Status | Body | Meaning |
|---|---|---|
| `201` | `{ "episode": <Episode card> }` | Added. Its folder, `episode.json`, `episode.md` and `thumbnail.jpg` now exist. |
| `200` | `{ "episode": <Episode card>, "already": true }` | Same video id is already in the library. Nothing was made. |
| `409` | `{ "confirm": "This is 10 h long and will take a while. Add anyway?" }` | Over 6 h. Nothing was made. Send again with `"long_ok": true` to add it. |
| `422` | `{ "refused": "<one plain sentence>" }` | Can't be added (not YouTube, playlist or channel link, private, removed, members-only, age-gated, live or not out yet). Nothing was made. |

### `GET /api/episodes/{id}`
`{ "episode": <Episode card> }`, or `404`.

### `GET /api/episodes/{id}/thumbnail.jpg`
The Episode's saved thumbnail (`image/jpeg`), or `404`.
