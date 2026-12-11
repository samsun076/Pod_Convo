/**
 * One shared live-updates stream for the whole page. Components subscribe with `onLive`;
 * the stream opens with the first subscriber and closes with the last.
 */
import { connectEvents } from './events'

const KINDS = ['hello', 'episode', 'episode_removed', 'problems', 'chat', 'chat_gone', 'chat_draft', 'kept', 'speakers', 'best_model', 'models'] as const
/** `dropped` is ours, not the server's: the stream broke (maybe the server is gone). */
type Kind = (typeof KINDS)[number] | 'dropped'
type Handler = (data: never) => void

const subscribers = new Map<Kind, Set<Handler>>()
let stop: (() => void) | undefined
let count = 0

function deliver(kind: Kind, data: unknown) {
  for (const handler of subscribers.get(kind) ?? []) (handler as (data: unknown) => void)(data)
}

export function onLive<T>(kind: Kind, handler: (data: T) => void): () => void {
  const set = subscribers.get(kind) ?? new Set()
  subscribers.set(kind, set)
  set.add(handler as Handler)
  if (count++ === 0) {
    stop = connectEvents(
      Object.fromEntries(KINDS.map((k) => [k, (data: unknown) => deliver(k, data)])),
      { onError: () => deliver('dropped', null) },
    )
  }
  return () => {
    set.delete(handler as Handler)
    if (--count === 0) {
      stop?.()
      stop = undefined
    }
  }
}
