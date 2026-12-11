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
