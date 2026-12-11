/**
 * The one client for live updates (SSE, GET /api/events).
 * The browser retries dropped streams itself; when it gives up (stream CLOSED),
 * we open a fresh one after a short wait, forever, until `stop()` is called.
 */

type Handler = (data: unknown) => void

type Options = {
  url?: string
  retryMs?: number
  open?: (url: string) => EventSource
  /** Called each time the stream drops (the browser may be retrying already). */
  onError?: () => void
}

export function connectEvents(
  handlers: Record<string, Handler>,
  { url = '/api/events', retryMs = 2000, open = (u) => new EventSource(u), onError }: Options = {},
): () => void {
  let source: EventSource | undefined
  let retry: ReturnType<typeof setTimeout> | undefined
  let stopped = false

  const connect = () => {
    source = open(url)
    for (const [kind, handler] of Object.entries(handlers)) {
      source.addEventListener(kind, (event) => handler(JSON.parse((event as MessageEvent).data)))
    }
    source.addEventListener('error', () => {
      if (!stopped) onError?.()
      if (stopped || source?.readyState !== 2) return // 2 = CLOSED; otherwise the browser is retrying
      retry = setTimeout(connect, retryMs)
    })
  }

  connect()
  return () => {
    stopped = true
    clearTimeout(retry)
    source?.close()
  }
}
