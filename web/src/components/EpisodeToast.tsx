import { TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { listEpisodes, type Episode } from '@/lib/api'
import { onLive } from '@/lib/live'
import { currentRoute, openHub } from '@/lib/route'
import { Thumbnail } from './Thumbnail'

const TOAST_MS = 8000

type Toast = { kind: 'failed' | 'chat' | 'ready'; episode: Episode }

/**
 * One toast, on any page, when an Episode breaks (spec §12), when its Chat opens (the Transcript is done) and when it
 * is ready (spec §10). None is toasted in that Episode's own Hub, which shows it already.
 */
export function EpisodeToast() {
  const [toast, setToast] = useState<Toast | null>(null)
  const seen = useRef(new Map<string, string>()) // the last status each Episode was seen in
  const chatOpened = useRef(new Set<string>())

  // What each Episode was when this window opened, so one that breaks later is a change (live updates win).
  useEffect(() => {
    listEpisodes()
      .then((all) => all.forEach((e) => seen.current.has(e.id) || seen.current.set(e.id, e.status)))
      .catch(() => {})
  }, [])

  useEffect(
    () =>
      onLive<Episode>('episode', (episode) => {
        const before = seen.current.get(episode.id)
        seen.current.set(episode.id, episode.status)
        const route = currentRoute()
        const here = route.screen === 'hub' && route.id === episode.id // its own Hub, also as "Already in your library"
        // Only when it breaks, not when the same failed card comes again (opening its Hub saves it once more).
        if (episode.status === 'failed') {
          // A status this window never saw is no change (another window opened its Hub, say).
          if (before !== undefined && before !== 'failed' && !here) setToast({ kind: 'failed', episode })
          return
        }
        // The save right after Find who is speaking: the Transcript is done, so Chat opens.
        if (episode.step === 'speakers' && episode.steps_done.includes('speakers')) {
          if (chatOpened.current.has(episode.id)) return
          chatOpened.current.add(episode.id)
          if (!here) setToast({ kind: 'chat', episode })
          return
        }
        if (episode.status === 'ready' && before !== undefined && before !== 'ready' && !here)
          setToast({ kind: 'ready', episode })
      }),
    [],
  )
  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), TOAST_MS)
    return () => clearTimeout(timer)
  }, [toast])

  if (!toast) return null
  const { kind, episode } = toast
  return (
    <div
      role="status"
      className="fixed right-toast-edge bottom-toast-edge z-20 flex max-w-toast items-center gap-toast-gap rounded-xl bg-popover py-toast-pad pr-toast-pad pl-toast-gap text-note text-popover-foreground shadow-toast"
    >
      <Thumbnail id={episode.id} className="w-toast-thumb shrink-0 rounded-sm" />
      {kind === 'failed' && <TriangleAlert aria-hidden className="size-icon-sm shrink-0 text-destructive" />}
      <span className="min-w-0">
        {kind === 'failed' ? (
          <>
            <b className="font-semibold">Didn't finish:</b> {episode.error?.message}
          </>
        ) : (
          <>
            <b className="font-semibold">{kind === 'chat' ? 'Chat is open.' : 'Ready.'}</b>{' '}
            <span className="line-clamp-1 text-muted-foreground">{episode.title}</span>
          </>
        )}
      </span>
      <Button
        size="sm"
        variant="secondary"
        onClick={() => {
          openHub(episode.id)
          setToast(null)
        }}
        className="h-small-button-height shrink-0 px-small-button-x"
      >
        Open it
      </Button>
    </div>
  )
}
