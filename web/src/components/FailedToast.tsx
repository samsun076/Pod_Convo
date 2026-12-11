import { TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import type { Episode } from '@/lib/api'
import { onLive } from '@/lib/live'
import { openHub } from '@/lib/route'
import { Thumbnail } from './Thumbnail'

const TOAST_MS = 8000

/** One toast, on any page, each time an Episode breaks (spec §12: card + Hub + toast). */
export function FailedToast() {
  const [failed, setFailed] = useState<Episode | null>(null)
  useEffect(() => onLive<Episode>('episode', (episode) => episode.status === 'failed' && setFailed(episode)), [])
  useEffect(() => {
    if (!failed) return
    const timer = setTimeout(() => setFailed(null), TOAST_MS)
    return () => clearTimeout(timer)
  }, [failed])

  if (!failed) return null
  return (
    <div
      role="status"
      className="fixed right-toast-edge bottom-toast-edge z-20 flex max-w-toast items-center gap-toast-gap rounded-xl bg-popover py-toast-pad pr-toast-pad pl-toast-gap text-note text-popover-foreground shadow-toast"
    >
      <Thumbnail id={failed.id} className="w-toast-thumb shrink-0 rounded-sm" />
      <TriangleAlert aria-hidden className="size-icon-sm shrink-0 text-destructive" />
      <span className="min-w-0">
        <b className="font-semibold">Didn't finish:</b> {failed.error?.message}
      </span>
      <Button
        size="sm"
        variant="secondary"
        onClick={() => {
          openHub(failed.id)
          setFailed(null)
        }}
        className="h-small-button-height px-small-button-x"
      >
        Open it
      </Button>
    </div>
  )
}
