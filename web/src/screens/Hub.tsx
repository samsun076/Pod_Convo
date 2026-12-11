import { ArrowLeft, Check, RotateCw, TriangleAlert } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ErrorDetails } from '@/components/ErrorDetails'
import { Progress } from '@/components/Progress'
import { Thumbnail } from '@/components/Thumbnail'
import { Button } from '@/components/ui/button'
import { cancelEpisode, getEpisode, retryEpisode, type Episode } from '@/lib/api'
import { length, STEPS, statusText } from '@/lib/format'
import { onLive } from '@/lib/live'
import { openHome } from '@/lib/route'
import { cn } from '@/lib/utils'

/** One Episode's Hub. For now: who, what, how long, its steps, and Cancel / Retry. */
export function Hub({ id, already }: { id: string; already: boolean }) {
  const [episode, setEpisode] = useState<Episode | null | undefined>(undefined)
  useEffect(() => {
    getEpisode(id).then(setEpisode)
    const offChanged = onLive<Episode>('episode', (changed) => changed.id === id && setEpisode(changed))
    const offRemoved = onLive<{ id: string }>('episode_removed', (removed) => removed.id === id && openHome())
    return () => {
      offChanged()
      offRemoved()
    }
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
              {length(episode.duration)} · {statusText(episode)}
            </div>
            {episode.warning && <div className="text-meta text-amber">{episode.warning}</div>}
          </div>
          {episode.status === 'failed' && episode.error && <ErrorBox episode={episode} onChange={setEpisode} />}
          <Steps episode={episode} />
          {episode.can_cancel && (
            <div className="flex items-center gap-note-gap">
              <Button
                size="sm"
                variant="outline"
                onClick={() => cancelEpisode(episode.id).then((ok) => ok && openHome())}
                className="h-small-button-height px-small-button-x"
              >
                Cancel
              </Button>
              <span className="text-meta text-muted-foreground">Chat opens once the Transcript is done.</span>
            </div>
          )}
        </>
      )}
    </main>
  )
}

function ErrorBox({ episode, onChange }: { episode: Episode; onChange: (episode: Episode) => void }) {
  const error = episode.error!
  return (
    <section className="rounded-xl bg-red-soft p-error-pad shadow-error">
      <h2 className="flex items-center gap-note-gap font-display text-error-title">
        <TriangleAlert aria-hidden className="size-icon shrink-0 text-destructive" />
        {error.message}
      </h2>
      <p className="mt-meta-gap mb-error-gap text-muted-foreground">{error.advice}</p>
      <Button
        size="sm"
        variant="destructive"
        onClick={() => retryEpisode(episode.id).then((retried) => retried && onChange(retried))}
        className="h-small-button-height px-small-button-x"
      >
        <RotateCw aria-hidden className="size-icon-sm" />
        Retry
      </Button>
      <ErrorDetails details={error.details} />
    </section>
  )
}

/** The four steps (spec §6): done, on now (with %), or still to come. */
function Steps({ episode }: { episode: Episode }) {
  const working = !['ready', 'in_line'].includes(episode.status)
  return (
    <ol aria-label="Steps" className="flex flex-col">
      {STEPS.map(([id, name]) => {
        const done = episode.steps_done.includes(id)
        const now = working && !done && id === episode.step
        return (
          <li
            key={id}
            className={cn(
              'grid grid-cols-[var(--spacing-step-dot)_1fr] items-center gap-step-gap rounded-xl px-step-x py-step-y',
              now && 'bg-soft',
            )}
          >
            <span
              role={done ? 'img' : undefined}
              aria-label={done ? 'Done' : undefined}
              aria-hidden={!done}
              className={cn(
                'grid size-step-dot place-items-center rounded-pill text-primary-foreground',
                done ? 'bg-green' : now ? 'ring-2 ring-primary ring-inset' : 'ring-1 ring-line-strong ring-inset',
              )}
            >
              {done && <Check aria-hidden className="size-icon-sm" strokeWidth={3} />}
            </span>
            <div>
              <b className="font-semibold">{name}</b>
              {now && (
                <small className="block text-meta text-muted-foreground">
                  {episode.status === 'working'
                    ? episode.note
                      ? statusText(episode)
                      : `${episode.progress ?? 0}%`
                    : statusText(episode)}
                </small>
              )}
              {now && episode.status === 'working' && <Progress value={episode.progress ?? 0} className="mt-bar-top" />}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
