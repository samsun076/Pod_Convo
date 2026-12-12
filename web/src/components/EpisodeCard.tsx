import { RotateCw, TriangleAlert, WifiOff } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { retryEpisode, type Episode } from '@/lib/api'
import { length, openedText, statusText } from '@/lib/format'
import { openHub } from '@/lib/route'
import { NewBadge } from './InTheWorks'
import { Progress } from './Progress'
import { Thumbnail } from './Thumbnail'

/** One Episode on Home: thumbnail, Show, title, length and where it is (step and %, or what broke). */
export function EpisodeCard({ episode, onChange }: { episode: Episode; onChange: (episode: Episode) => void }) {
  const failed = episode.status === 'failed'
  return (
    <article
      aria-label={episode.title}
      onClick={() => openHub(episode.id)}
      className="group flex min-w-0 cursor-pointer flex-col gap-card-gap"
    >
      <Thumbnail id={episode.id} className="rounded-xl" />
      <div className="flex min-w-0 flex-col gap-meta-gap">
        <div className="text-meta font-medium text-muted-foreground">{episode.show}</div>
        <h3 className="line-clamp-2 font-display text-card-title">
          {episode.new && <NewBadge />}
          {episode.title}
        </h3>
        {failed && episode.error ? (
          <>
            <div className="flex items-center gap-note-gap text-note text-destructive">
              <TriangleAlert aria-hidden className="size-icon-sm shrink-0" />
              {episode.error.message}
            </div>
            <Button
              size="sm"
              variant="destructive"
              onClick={async (event) => {
                event.stopPropagation()
                const retried = await retryEpisode(episode.id)
                if (retried) onChange(retried)
              }}
              className="mt-meta-gap h-small-button-height self-start px-small-button-x"
            >
              <RotateCw aria-hidden className="size-icon-sm" />
              Retry
            </Button>
          </>
        ) : (
          <div className="flex items-center gap-note-gap text-meta text-dim">
            {episode.status === 'waiting' && !episode.note && <WifiOff aria-hidden className="size-icon-sm shrink-0" />}
            {length(episode.duration)} · {episode.status === 'ready' ? openedText(episode.opened) : statusText(episode)}
          </div>
        )}
        {episode.status === 'working' && episode.progress !== null && (
          <Progress value={episode.progress} className="mt-bar-top" />
        )}
        {episode.warning && (
          <div className="flex items-center gap-note-gap text-meta text-amber">
            <TriangleAlert aria-hidden className="size-icon-sm shrink-0" />
            {episode.warning}
          </div>
        )}
      </div>
    </article>
  )
}
