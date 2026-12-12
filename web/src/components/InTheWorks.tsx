import { RotateCw, WifiOff } from 'lucide-react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { retryEpisode, type Episode } from '@/lib/api'
import { length, statusText } from '@/lib/format'
import { openHub } from '@/lib/route'
import { cn } from '@/lib/utils'
import { Progress } from './Progress'
import { Thumbnail } from './Thumbnail'

/** Home's right half (also when there is no Pick up beside it): In the works (working, in line, failed, waiting) and Ready for you (not opened yet). */
export function InTheWorks({
  works,
  ready,
  onChange,
}: {
  works: Episode[]
  ready: Episode[]
  onChange: (episode: Episode) => void
}) {
  return (
    <div className="col-start-2 flex flex-col gap-panel-gap rounded-panel bg-glass p-panel shadow-hairline backdrop-blur-glass">
      {works.length > 0 && (
        <Part title="In the works">
          {works.map((episode) => (
            <Row key={episode.id} episode={episode}>
              <WorkStatus episode={episode} onChange={onChange} />
            </Row>
          ))}
        </Part>
      )}
      {ready.length > 0 && (
        <Part title="Ready for you" next={works.length > 0}>
          {ready.map((episode) => (
            <Row key={episode.id} episode={episode} isNew={episode.new}>
              <small className="mt-meta-gap block text-meta text-muted-foreground">
                {episode.show} · {length(episode.duration)} ·{' '}
                {episode.new ? 'Finished while you were away' : 'Not opened yet'}
              </small>
            </Row>
          ))}
        </Part>
      )}
      {works.length === 0 && ready.length === 0 && (
        <Part title="In the works">
          <li className="text-note text-muted-foreground">Nothing is being made. Paste a link to add an Episode.</li>
        </Part>
      )}
    </div>
  )
}

function Part({ title, next, children }: { title: string; next?: boolean; children: ReactNode }) {
  return (
    <section aria-label={title} className={cn('flex flex-col gap-panel-gap', next && 'mt-panel-rule-top border-t pt-panel-rule-pad')}>
      <h3 className="text-label-big text-muted-foreground uppercase">{title}</h3>
      <ul className="flex flex-col gap-panel-gap">{children}</ul>
    </section>
  )
}

function Row({ episode, isNew, children }: { episode: Episode; isNew?: boolean; children: ReactNode }) {
  return (
    <li
      onClick={() => openHub(episode.id)}
      className="grid cursor-pointer grid-cols-[var(--spacing-row-thumb)_1fr] items-center gap-row-thumb-gap"
    >
      <Thumbnail id={episode.id} className={cn('rounded-thumb', episode.status === 'failed' && 'grayscale')} />
      <div className="min-w-0">
        <b className="line-clamp-2 font-display text-row-title">
          {isNew && <NewBadge />}
          {episode.title}
        </b>
        {children}
      </div>
    </li>
  )
}

/** The orange New: finished while you were away. Beside the title, never on the thumbnail. */
export function NewBadge() {
  return (
    <span className="mr-badge-gap inline-block rounded-badge bg-primary px-badge-x align-middle text-badge text-primary-foreground uppercase">
      New
    </span>
  )
}

function WorkStatus({ episode, onChange }: { episode: Episode; onChange: (episode: Episode) => void }) {
  if (episode.status === 'failed')
    return (
      <>
        <small className="mt-meta-gap block text-meta text-destructive">{episode.error?.message}</small>
        <Button
          size="sm"
          variant="destructive"
          onClick={async (event) => {
            event.stopPropagation()
            const retried = await retryEpisode(episode.id)
            if (retried) onChange(retried)
          }}
          className="mt-bar-top h-small-button-height px-small-button-x"
        >
          <RotateCw aria-hidden className="size-icon-sm" />
          Retry
        </Button>
      </>
    )
  return (
    <>
      <small className="mt-meta-gap flex items-center gap-note-gap text-meta text-muted-foreground">
        {episode.status === 'waiting' && !episode.note && <WifiOff aria-hidden className="size-icon-sm shrink-0" />}
        {statusText(episode)}
      </small>
      {episode.status === 'working' && episode.progress !== null && (
        <Progress value={episode.progress} className="mt-bar-top" />
      )}
    </>
  )
}
