import { TriangleAlert } from 'lucide-react'
import type { Episode } from '@/lib/api'
import { length, statusText } from '@/lib/format'
import { openHub } from '@/lib/route'
import { Thumbnail } from './Thumbnail'

/** One Episode on Home: thumbnail, Show, title, length and status. */
export function EpisodeCard({ episode }: { episode: Episode }) {
  return (
    <article
      aria-label={episode.title}
      onClick={() => openHub(episode.id)}
      className="group flex min-w-0 cursor-pointer flex-col gap-card-gap"
    >
      <Thumbnail id={episode.id} className="rounded-xl" />
      <div className="flex min-w-0 flex-col gap-meta-gap">
        <div className="text-meta font-medium text-muted-foreground">{episode.show}</div>
        <h3 className="line-clamp-2 font-display text-card-title">{episode.title}</h3>
        <div className="text-meta text-dim">
          {length(episode.duration)} · {statusText(episode.status)}
        </div>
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
