import { ArrowLeft, Check } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Thumbnail } from '@/components/Thumbnail'
import { Button } from '@/components/ui/button'
import { getEpisode, type Episode } from '@/lib/api'
import { length, statusText } from '@/lib/format'
import { openHome } from '@/lib/route'

/** One Episode's Hub. For now: who, what, how long, and where it is in line. */
export function Hub({ id, already }: { id: string; already: boolean }) {
  const [episode, setEpisode] = useState<Episode | null | undefined>(undefined)
  useEffect(() => {
    getEpisode(id).then(setEpisode)
  }, [id])

  return (
    <main className="mx-auto flex max-w-hub flex-col gap-hub-gap px-page-x pt-hub-top pb-hero-bottom">
      <div className="flex items-center justify-between">
        <Button variant="ghost" size="sm" onClick={openHome} className="h-small-button-height px-small-button-x">
          <ArrowLeft aria-hidden className="size-icon-sm" />
          Home
        </Button>
        {already && (
          <span className="flex items-center gap-button-gap rounded-pill bg-chip px-small-button-x py-meta-gap text-meta font-medium text-chip-foreground">
            <Check aria-hidden className="size-icon-sm" />
            Already in your library
          </span>
        )}
      </div>
      {episode === null && <p className="text-muted-foreground">This Episode isn't in your library.</p>}
      {episode && (
        <>
          <Thumbnail id={episode.id} className="rounded-xl" />
          <div className="flex flex-col gap-meta-gap">
            <div className="text-meta font-medium text-muted-foreground">{episode.show}</div>
            <h1 className="font-display text-hub-title">{episode.title}</h1>
            <div className="text-meta text-dim">
              {length(episode.duration)} · {statusText(episode.status)}
            </div>
            {episode.warning && <div className="text-meta text-amber">{episode.warning}</div>}
          </div>
        </>
      )}
    </main>
  )
}
