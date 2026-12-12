import { Plus } from 'lucide-react'
import { thumbnailUrl, type Episode } from '@/lib/api'
import type { Shelf as ShelfData } from '@/lib/library'
import { EpisodeCard } from './EpisodeCard'

/** One Show's Episodes on Home's 4-column grid, ending in a dashed More from ‹Show› tile. */
export function Shelf({ shelf, onChange }: { shelf: ShelfData; onChange: (episode: Episode) => void }) {
  const count = shelf.episodes.length
  return (
    <section aria-label={shelf.show} className="mb-shelf-bottom">
      <h3 className="mb-shelf-head flex items-baseline gap-note-gap font-display text-shelf">
        {shelf.show}
        <span className="font-sans text-note font-medium tracking-normal text-muted-foreground">
          {count} {count === 1 ? 'Episode' : 'Episodes'}
        </span>
      </h3>
      <div className="grid shelf-cols grid-flow-col items-start gap-cards-gap overflow-x-auto pb-shelf-scroll">
        {shelf.episodes.map((episode) => (
          <EpisodeCard key={episode.id} episode={episode} onChange={onChange} />
        ))}
        <a href={shelf.url} target="_blank" rel="noreferrer" className="group flex min-w-0 flex-col gap-card-gap">
          <div className="relative isolate grid aspect-video place-items-center overflow-hidden rounded-xl more-border border-dashed border-line-strong text-muted-foreground transition-colors group-hover:border-primary group-hover:text-primary">
            <img
              src={thumbnailUrl(shelf.episodes[0].id)}
              alt=""
              className="absolute inset-0 -z-10 size-full scale-110 object-cover blur-more more-thumb"
            />
            <span className="grid size-more place-items-center rounded-full bg-card2">
              <Plus aria-hidden className="size-icon" />
            </span>
          </div>
          <div className="flex min-w-0 flex-col gap-meta-gap">
            <div className="text-meta font-medium text-muted-foreground">{shelf.show}</div>
            <div className="font-display text-card-title text-muted-foreground">More from {shelf.show}</div>
            <div className="text-meta text-dim">Opens the Show on YouTube ↗</div>
          </div>
        </a>
      </div>
    </section>
  )
}
