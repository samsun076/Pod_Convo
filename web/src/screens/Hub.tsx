import { ArrowLeft, Bookmark, Check, RotateCw, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Answer } from '@/components/Answer'
import { ChatPane } from '@/components/ChatPane'
import { ErrorDetails } from '@/components/ErrorDetails'
import { Progress } from '@/components/Progress'
import { TimeChip } from '@/components/TimeChip'
import { Button } from '@/components/ui/button'
import { cancelEpisode, getEpisode, retryEpisode, thumbnailUrl, type Episode, type YouTubeInfo } from '@/lib/api'
import { MAX_LEFT, MIN_LEFT, useDivider } from '@/lib/divider'
import { about, day, estimate, length, STEPS, statusText } from '@/lib/format'
import { useKept, type Kept } from '@/lib/kept'
import { onLive } from '@/lib/live'
import { usePlayer, type Player } from '@/lib/player'
import { openHome } from '@/lib/route'
import { currentLine, speakerName, useTranscript, type Transcript } from '@/lib/transcript'
import { cn } from '@/lib/utils'

const TABS = ['Summary', 'Transcript', 'Kept'] as const
type Tab = (typeof TABS)[number]

/**
 * One Episode's Hub (spec §9, layout B): the video on the left with its tabs under it, Chat on the
 * right, a draggable divider between them.
 */
export function Hub({ id, already }: { id: string; already: boolean }) {
  const [episode, setEpisode] = useState<Episode | null | undefined>(undefined)
  const [youtube, setYouTube] = useState<YouTubeInfo | null>(null)
  const [tab, setTab] = useState<Tab>('Summary')
  const player = usePlayer(id)
  const transcript = useTranscript(episode)
  const divider = useDivider()
  const kept = useKept(id)
  const count = kept.all.length

  useEffect(() => {
    getEpisode(id).then((found) => {
      setEpisode(found?.episode ?? null)
      setYouTube(found?.youtube ?? null)
    })
    const offChanged = onLive<Episode>('episode', (changed) => changed.id === id && setEpisode(changed))
    const offRemoved = onLive<{ id: string }>('episode_removed', (removed) => removed.id === id && openHome())
    return () => {
      offChanged()
      offRemoved()
    }
  }, [id])

  return (
    <div className="relative isolate flex min-h-0 flex-1 flex-col overflow-hidden">
      {/* A very faint glow from the thumbnail, at the top only (spec §13). */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-glow overflow-hidden opacity-22"
      >
        <img src={thumbnailUrl(id)} alt="" className="size-full scale-110 object-cover blur-glow saturate-150" />
        <div className="absolute inset-0 bg-linear-to-b from-transparent to-background" />
      </div>
      <header className="flex h-top shrink-0 items-center gap-crumb-gap px-top-x">
        <Button variant="ghost" size="sm" onClick={openHome} className="h-small-button-height px-small-button-x text-muted-foreground">
          <ArrowLeft aria-hidden className="size-icon-sm" />
          Home
        </Button>
        {episode && (
          <div className="flex min-w-0 flex-1 items-center gap-crumb-gap">
            <span aria-hidden className="text-dim">/</span>
            <span className="whitespace-nowrap text-muted-foreground">{episode.show}</span>
            <span aria-hidden className="text-dim">/</span>
            <span className="truncate font-display text-crumb">{episode.title}</span>
          </div>
        )}
        {episode && count > 0 && (
          <button
            onClick={() => setTab('Kept')}
            className="ml-auto flex h-pill shrink-0 items-center gap-button-gap rounded-pill bg-card2 px-pill-x text-button font-medium"
          >
            <Bookmark aria-hidden className="size-icon-sm" />
            Kept <span className="text-muted-foreground">{count}</span>
          </button>
        )}
        {already && episode && (
          <span className="ml-auto flex shrink-0 items-center gap-button-gap rounded-pill bg-chip px-small-button-x py-meta-gap text-meta font-medium text-chip-foreground">
            <Check aria-hidden className="size-icon-sm" />
            Already in your library
          </span>
        )}
      </header>
      {episode === null && <p className="px-top-x text-muted-foreground">This Episode isn't in your library.</p>}
      <div
        ref={divider.hub}
        className={cn(
          'flex min-h-0 flex-1',
          episode === null && 'hidden',
          divider.dragging && 'cursor-col-resize select-none [&_iframe]:pointer-events-none',
        )}
      >
        <section aria-label="Episode" className="flex min-h-0 min-w-0 flex-col" style={{ width: `${divider.left}%` }}>
          <div className="mx-video mt-video aspect-video shrink-0 overflow-hidden rounded-lg bg-video">
            <div ref={player.ref} className="size-full" />
          </div>
          {episode && (
            <>
              <div className="shrink-0 px-ehead-x pt-ehead-top">
                <h1 className="font-display text-ehead">{episode.title}</h1>
                <div className="mt-ehead-meta text-ehead-meta text-muted-foreground">
                  {[episode.show, youtube?.upload_date && day(youtube.upload_date), length(episode.duration)]
                    .filter(Boolean)
                    .join(' · ')}
                </div>
                {episode.warning && <div className="mt-ehead-meta text-meta text-amber">{episode.warning}</div>}
              </div>
              <div role="tablist" className="flex shrink-0 gap-tabs-gap px-tabs-x pt-tabs-top pb-tabs-bottom">
                {TABS.map((name) => (
                  <button
                    key={name}
                    role="tab"
                    aria-selected={tab === name}
                    onClick={() => setTab(name)}
                    className={cn(
                      'rounded-pill px-tab-x py-tab-y text-tab font-semibold',
                      tab === name ? 'bg-ink text-background' : 'bg-chip text-muted-foreground',
                    )}
                  >
                    {name}
                    {name === 'Kept' && count > 0 && (
                      <>
                        {' '}
                        <span className="text-tab-count opacity-60">{count}</span>
                      </>
                    )}
                  </button>
                ))}
                {episode.status === 'working' && (
                  <span className="ml-auto flex items-center gap-1.5 text-meta text-muted-foreground">
                    <span aria-hidden className="size-pulse animate-pulse rounded-pill bg-primary" />
                    Working
                  </span>
                )}
              </div>
              <div role="tabpanel" aria-label={tab} className="min-h-0 flex-1 overflow-auto px-pane-x pt-pane-top pb-pane-bottom">
                {tab === 'Summary' && <SummaryTab episode={episode} youtube={youtube} player={player} onChange={setEpisode} />}
                {tab === 'Transcript' && <TranscriptTab episode={episode} transcript={transcript} player={player} />}
                {tab === 'Kept' && <KeptTab kept={kept} player={player} />}
              </div>
            </>
          )}
        </section>
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize"
          aria-valuenow={divider.left}
          aria-valuemin={MIN_LEFT}
          aria-valuemax={MAX_LEFT}
          title="Drag to resize · double-click to reset"
          {...divider.handlers}
          className="group relative z-10 -mx-divider-overlap w-divider shrink-0 cursor-col-resize touch-none"
        >
          <span className="absolute inset-y-0 left-1/2 w-px bg-border group-hover:w-0.5 group-hover:bg-primary group-active:w-0.5 group-active:bg-primary" />
        </div>
        <section aria-label="Chat" className="flex min-h-0 min-w-0 flex-1 flex-col">
          <ChatPane id={id} open={transcript.done} player={player} kept={kept} />
        </section>
      </div>
    </div>
  )
}

/** While there is no Summary yet: the steps (with Cancel) or what broke, then the free YouTube info. */
function SummaryTab({
  episode,
  youtube,
  player,
  onChange,
}: {
  episode: Episode
  youtube: YouTubeInfo | null
  player: Player
  onChange: (episode: Episode) => void
}) {
  return (
    <div className="flex flex-col gap-section-gap">
      {episode.status === 'failed' && episode.error && <ErrorBox episode={episode} onChange={onChange} />}
      {episode.status !== 'ready' && <Steps episode={episode} />}
      {episode.can_cancel && episode.status !== 'ready' && (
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
      {youtube && (youtube.description || youtube.chapters.length > 0) && (
        <div>
          <h2 className="mb-label-bottom text-label text-muted-foreground uppercase">
            From YouTube{episode.status === 'ready' ? '' : ', while you wait'}
          </h2>
          {youtube.description && (
            <p className="text-read whitespace-pre-line text-muted-foreground">{youtube.description}</p>
          )}
          {youtube.chapters.length > 0 && (
            <>
              <h3 className="mt-label-top mb-label-bottom text-label text-muted-foreground uppercase">Chapters</h3>
              <ol aria-label="Chapters" className="flex flex-col">
                {youtube.chapters.map((chapter) => (
                  <li key={chapter.start} className="grid grid-cols-[var(--spacing-chapter-time)_1fr] items-baseline gap-toast-gap py-chapter-y">
                    <span>
                      <TimeChip seconds={chapter.start} player={player} />
                    </span>
                    <b className="text-chapter font-medium">{chapter.title}</b>
                  </li>
                ))}
              </ol>
            </>
          )}
        </div>
      )}
    </div>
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

/** The four steps (spec §6): done, on now (with % and time left), or still to come (about how long). */
function Steps({ episode }: { episode: Episode }) {
  const going = ['working', 'in_line', 'waiting'].includes(episode.status)
  const working = episode.status !== 'in_line'
  return (
    <ol aria-label="Steps" className="flex flex-col">
      {STEPS.map(([id, name]) => {
        const done = episode.steps_done.includes(id)
        const now = working && !done && id === episode.step
        let detail = ''
        if (done) detail = going ? 'Done' : ''
        else if (now && episode.status === 'working' && !episode.note) {
          const left = (estimate(id, episode.duration) * (100 - (episode.progress ?? 0))) / 100
          detail = `${episode.progress ?? 0}% · about ${about(left)} left`
        } else if (now) detail = statusText(episode)
        else if (going) detail = `About ${about(estimate(id, episode.duration))}`
        return (
          <li
            key={id}
            className={cn(
              'grid grid-cols-[var(--spacing-step-dot)_1fr] items-center gap-step-gap rounded-lg px-step-x py-step-y',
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
              {detail && <small className="block text-meta text-muted-foreground">{detail}</small>}
              {now && episode.status === 'working' && <Progress value={episode.progress ?? 0} className="mt-bar-top" />}
            </div>
          </li>
        )
      })}
    </ol>
  )
}

/** Paragraphs with Speaker and start time; click a time to jump there. The playing one is bright. */
function TranscriptTab({ episode, transcript, player }: { episode: Episode; transcript: Transcript; player: Player }) {
  const playing = currentLine(transcript.lines, player.time)
  const paragraphs = useRef<(HTMLElement | null)[]>([])
  const { jumped } = player
  useEffect(() => {
    // a ▶ chip anywhere jumped the video: show that moment here too
    if (jumped) paragraphs.current[currentLine(transcript.lines, jumped.seconds)]?.scrollIntoView?.({ block: 'center' })
  }, [jumped, transcript.lines])
  const making = !transcript.done && episode.status === 'working' && episode.step === 'transcript'
  if (!transcript.lines.length && !making) {
    return <p className="text-muted-foreground">The Transcript shows here as soon as it is being made.</p>
  }
  return (
    <div className="pl-step-x">
      {transcript.lines.map((line, i) => (
        <article
          key={`${line.start}-${i}`}
          ref={(element) => {
            paragraphs.current[i] = element
          }}
          aria-current={i === playing || undefined}
          className={cn(
            'relative mb-para',
            i === playing &&
              'before:absolute before:inset-y-0 before:left-current-mark before:w-0.5 before:rounded-pill before:bg-primary',
          )}
        >
          <div className="mb-who flex items-center gap-note-gap text-who font-semibold">
            <SpeakerMark transcript={transcript} id={line.speaker} />
            <TimeChip seconds={line.start} player={player} />
          </div>
          <p className={cn('text-read', i === playing ? 'text-foreground' : 'text-muted-foreground')}>{line.text}</p>
        </article>
      ))}
      {making && (
        <div className="flex items-center gap-note-gap text-meta text-muted-foreground">
          <span aria-hidden className="size-spinner animate-spin rounded-pill border-2 border-line-strong border-t-primary" />
          Writing more as it goes · {episode.progress ?? 0}%
        </div>
      )}
    </div>
  )
}

function SpeakerMark({ transcript, id }: { transcript: Transcript; id: string }) {
  const name = speakerName(transcript.speakers, id)
  const number = transcript.speakers.findIndex((s) => s.id === id) + 1
  return (
    <span className="inline-flex h-speaker-height items-center gap-1.5 rounded-pill bg-card2 pr-speaker-right pl-speaker-left text-meta font-medium">
      <i aria-hidden className="grid size-avatar place-items-center rounded-pill bg-speaker text-avatar font-bold text-primary-foreground not-italic">
        {number}
      </i>
      {name}
    </span>
  )
}

/** The Kept answers for this Episode, newest first: question, answer with its ▶ chips, and which Chat it came from. */
function KeptTab({ kept, player }: { kept: Kept; player: Player }) {
  if (!kept.all.length) return <p className="text-muted-foreground">Nothing kept yet. Press Keep under any Chat answer.</p>
  return (
    <div className="flex flex-col gap-kept-gap">
      {kept.all.map((entry) => (
        <article key={entry.id} className="rounded-lg px-kept-x py-kept-y shadow-hairline">
          <h3 className="mb-kept-q text-kept-q font-semibold">{entry.question}</h3>
          <Answer text={entry.answer} links={entry.links} player={player} className="text-kept [&_p:last-child]:mb-0" />
          <small className="mt-kept-meta block text-meta text-muted-foreground">
            Kept {day(entry.kept.slice(0, 10))} · from “{entry.chat_name}”
          </small>
        </article>
      ))}
    </div>
  )
}
