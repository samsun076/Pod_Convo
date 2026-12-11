import { ArrowLeft, Bookmark, Check, ChevronRight, Clock, Pencil, RotateCw, Sparkles, TriangleAlert } from 'lucide-react'
import { Fragment, useEffect, useRef, useState, type ReactNode } from 'react'
import { Answer } from '@/components/Answer'
import { ChatPane, type AskAbout } from '@/components/ChatPane'
import { ErrorDetails } from '@/components/ErrorDetails'
import { Progress } from '@/components/Progress'
import { SummaryView } from '@/components/SummaryView'
import { TimeChip } from '@/components/TimeChip'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  aiName,
  cancelEpisode,
  getEpisode,
  markOpened,
  nameSpeakers,
  retryEpisode,
  rewriteSummary,
  thumbnailUrl,
  type AdBreak,
  type AIWait,
  type Episode,
  type YouTubeInfo,
} from '@/lib/api'
import { MAX_LEFT, MIN_LEFT, useDivider } from '@/lib/divider'
import { about, clock, day, estimate, length, resetTime, STEPS, statusText } from '@/lib/format'
import { useKept, type Kept } from '@/lib/kept'
import { onLive } from '@/lib/live'
import { usePlayer, type Player } from '@/lib/player'
import { forgetMoment, openHome, openSettings } from '@/lib/route'
import { SettingsButton } from '@/components/TopBar'
import { useSignIn } from '@/lib/signin'
import { useSummary } from '@/lib/summary'
import {
  currentLine,
  speakerName,
  stretches,
  unnamed,
  useTranscript,
  type Line,
  type Speaker,
  type Transcript,
} from '@/lib/transcript'
import { cn } from '@/lib/utils'

const TABS = ['Summary', 'Transcript', 'Kept'] as const
type Tab = (typeof TABS)[number]

/**
 * One Episode's Hub (spec §9, layout B): the video on the left with its tabs under it, Chat on the
 * right, a draggable divider between them.
 */
export function Hub({
  id,
  already,
  moment,
}: {
  id: string
  already: boolean
  /** Opened at a moment (from Search): a new object each time, even for the same moment. */
  moment: { at: number | null } | null
}) {
  const [episode, setEpisode] = useState<Episode | null | undefined>(undefined)
  const [youtube, setYouTube] = useState<YouTubeInfo | null>(null)
  // opened at a moment (from Search): the Transcript tab, also when Search opens another moment here later
  const [tab, setTab] = useState<Tab>(moment?.at != null ? 'Transcript' : 'Summary')
  const [lastMoment, setLastMoment] = useState(moment)
  if (moment !== lastMoment) {
    setLastMoment(moment)
    if (moment?.at != null) setTab('Transcript')
  }
  const player = usePlayer(id)
  const [transcript, reloadTranscript] = useTranscript(episode)
  const { summary, older, pick, notAd } = useSummary(episode)
  // after Not an ad: where that Ad break was, to offer Rewrite Summary there, until it is pressed
  const [offerAt, setOfferAt] = useState<number | null>(null)
  const [editing, setEditing] = useState(false)
  const [askAbout, setAskAbout] = useState<AskAbout | null>(null) // the last Ask about this, for the Chat
  const divider = useDivider()
  const kept = useKept(id)
  const count = kept.all.length

  const { seek } = player
  useEffect(() => {
    // From Search: the video at that moment and the Transcript scrolled there (spec §14.2).
    if (moment?.at == null) return
    seek(moment.at)
    forgetMoment(id)
  }, [moment, id, seek])

  useEffect(() => {
    markOpened(id)
    let status: string | undefined // the status we last saw, to notice it turning ready
    getEpisode(id).then((found) => {
      status ??= found?.episode.status
      setEpisode(found?.episode ?? null)
      setYouTube(found?.youtube ?? null)
    })
    const offChanged = onLive<Episode>('episode', (changed) => {
      if (changed.id !== id) return
      // It finished while you watched: that counts as opened since it was ready (not for Ready for you or New).
      if (changed.status === 'ready' && status !== undefined && status !== 'ready') markOpened(id)
      status = changed.status
      setEpisode(changed)
    })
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
        <div className={cn('shrink-0', !(episode && (count > 0 || already)) && 'ml-auto')}>
          <SettingsButton />
        </div>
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
                <div className="mt-ehead-meta flex flex-wrap items-center gap-note-gap text-ehead-meta text-muted-foreground">
                  <span>
                    {[episode.show, youtube?.upload_date && day(youtube.upload_date), length(episode.duration)]
                      .filter(Boolean)
                      .join(' · ')}
                  </span>
                  {transcript.done && transcript.speakers.length > 0 && (
                    <>
                      <span aria-hidden>·</span>
                      {transcript.speakers.map((speaker) => (
                        <SpeakerMark key={speaker.id} transcript={transcript} id={speaker.id} />
                      ))}
                      <button
                        aria-label="Edit Speaker names"
                        onClick={() => setEditing(true)}
                        className="inline-flex items-center gap-meta-gap text-meta font-medium text-primary"
                      >
                        <Pencil aria-hidden className="size-icon-sm" />
                        Edit
                      </button>
                    </>
                  )}
                </div>
                {editing && (
                  <SpeakerEditor
                    id={id}
                    speakers={transcript.speakers}
                    onDone={() => {
                      setEditing(false)
                      reloadTranscript()
                    }}
                  />
                )}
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
                {tab === 'Summary' &&
                  (summary ? (
                    <div className="flex flex-col gap-section-gap">
                      {/* A Rewrite that broke or waits for an AI; the current Summary stays on show meanwhile. */}
                      {episode.step === 'summary' && episode.status === 'failed' && episode.error && (
                        <ErrorBox episode={episode} onChange={setEpisode} />
                      )}
                      {episode.step === 'summary' && episode.status === 'waiting_ai' && episode.waiting_for_ai && (
                        <WaitingBox wait={episode.waiting_for_ai} />
                      )}
                      <SummaryView
                        summary={summary}
                        player={player}
                        older={older}
                        canRewrite={episode.status === 'ready'}
                        rewriting={episode.step === 'summary' && ['in_line', 'working', 'waiting_ai'].includes(episode.status)}
                        canPick={!(episode.step === 'summary' && ['in_line', 'working', 'waiting'].includes(episode.status))}
                        onRewrite={() => rewriteSummary(id).then((now) => now && setEpisode(now))}
                        onPick={pick}
                        onAsk={(topic) => setAskAbout((last) => ({ topic, n: (last?.n ?? 0) + 1 }))}
                      />
                    </div>
                  ) : (
                    <SummaryTab episode={episode} youtube={youtube} player={player} onChange={setEpisode} />
                  ))}
                {tab === 'Transcript' && (
                  <TranscriptTab
                    episode={episode}
                    transcript={transcript}
                    player={player}
                    ads={summary?.ad_breaks ?? []}
                    onNotAd={async (start) => {
                      if (await notAd(start)) setOfferAt(start)
                    }}
                    offer={
                      offerAt !== null && {
                        at: offerAt,
                        node: (
                          <RewriteOffer
                            canRewrite={episode.status === 'ready'}
                            onRewrite={() =>
                              rewriteSummary(id).then((now) => {
                                if (!now) return
                                setEpisode(now)
                                setOfferAt(null)
                              })
                            }
                          />
                        ),
                      }
                    }
                    bar={
                      <NamesBar
                        transcript={transcript}
                        onConfirm={async () => {
                          const seen = Object.fromEntries(transcript.speakers.map((s) => [s.id, s.name]))
                          const saved = await nameSpeakers(id, {}, seen)
                          if (saved) reloadTranscript()
                          return !!saved
                        }}
                        onEdit={() => setEditing(true)}
                      />
                    }
                  />
                )}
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
        <section aria-label="Chat" className="relative flex min-h-0 min-w-0 flex-1 flex-col">
          <ChatPane
            id={id}
            open={transcript.done}
            player={player}
            kept={kept}
            starters={summary?.starters}
            askAbout={askAbout}
          />
        </section>
      </div>
    </div>
  )
}

/** While there is no Summary yet: the steps (with Cancel), what broke, or what it waits for; then the free YouTube
 * info (its chapters show only until the Summary exists). */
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
      {episode.status === 'waiting_ai' && episode.waiting_for_ai && <WaitingBox wait={episode.waiting_for_ai} />}
      {!['ready', 'waiting_ai'].includes(episode.status) && <Steps episode={episode} />}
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

/** The Speaker names and the Summary wait for an AI (spec §4 No AI yet, §12). They carry on by themselves: the server
 * looks now and then, and each sign-in check here that finds that AI signed in wakes it at once. */
function WaitingBox({ wait }: { wait: AIWait }) {
  const aiId = wait.ai ?? 'claude'
  const ai = aiName(aiId)
  const signIn = useSignIn(wait.reason === 'signed_out', aiId)
  if (wait.reason === 'usage_limit') {
    const when = wait.resets_at
      ? `${ai}'s limit resets at ${resetTime(wait.resets_at)}. Your Summary will continue then.`
      : `${ai} hit its usage limit. Your Summary will continue once it resets.`
    return (
      <section role="status" aria-label={when} className="rounded-xl bg-soft p-error-pad shadow-wait">
        <h2 className="flex items-center gap-note-gap font-display text-error-title">
          <Clock aria-hidden className="size-icon shrink-0 text-primary" />
          {when}
        </h2>
      </section>
    )
  }
  const signedOut = wait.reason === 'signed_out'
  const title = signedOut ? `Your Summary is waiting for ${ai}.` : 'Your Summary is waiting for an AI.'
  return (
    <section role="status" aria-label={title} className="rounded-xl bg-soft p-error-pad shadow-wait">
      <h2 className="flex items-center gap-note-gap font-display text-error-title">
        <Sparkles aria-hidden className="size-icon shrink-0 text-primary" />
        {title}
      </h2>
      <p className="mt-meta-gap mb-error-gap text-muted-foreground">
        {signedOut
          ? `${ai} is signed out. Sign in and the Summary and Speaker names carry on by themselves.`
          : 'Set up an AI to get your Summary. It carries on by itself.'}
      </p>
      <div className="flex items-center gap-note-gap">
        {signedOut && (
          <Button size="sm" onClick={signIn.signIn} className="h-small-button-height px-small-button-x">
            Sign in
          </Button>
        )}
        <Button
          size="sm"
          variant={signedOut ? 'ghost' : 'default'}
          onClick={openSettings}
          className="h-small-button-height px-small-button-x"
        >
          Open Settings
        </Button>
      </div>
      {wait.details && <ErrorDetails details={wait.details} />}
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

/** Paragraphs with Speaker and start time; click a time to jump there. The playing one is bright. Each Ad break is
 * one folded grey bar. */
function TranscriptTab({
  episode,
  transcript,
  player,
  ads,
  onNotAd,
  offer,
  bar,
}: {
  episode: Episode
  transcript: Transcript
  player: Player
  ads: AdBreak[]
  onNotAd: (start: number) => void
  /** Rewrite Summary, offered where the Ad break the user just said is not an ad was (`at`: its start). */
  offer: { at: number; node: ReactNode } | false
  bar: ReactNode
}) {
  const playing = currentLine(transcript.lines, player.time)
  const offerIndex = offer ? transcript.lines.findIndex((line) => line.start >= offer.at) : -1
  const paragraphs = useRef<(HTMLElement | null)[]>([])
  const { jumped } = player
  const jumpedTo = jumped ? currentLine(transcript.lines, jumped.seconds) : -1 // the paragraph a ▶ or Search jumped to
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
      {bar}
      {stretches(transcript.lines, ads).map((stretch) =>
        stretch.ad ? (
          <AdBar
            key={`ad-${stretch.ad.start}`}
            ad={stretch.ad}
            onNotAd={onNotAd}
            jump={jumped && stretch.lines.some(({ index }) => index === jumpedTo) ? jumped : null}
          >
            {stretch.lines.map(paragraph)}
          </AdBar>
        ) : (
          stretch.lines.map(paragraph)
        ),
      )}
      {making && (
        <div className="flex items-center gap-note-gap text-meta text-muted-foreground">
          <span aria-hidden className="size-spinner animate-spin rounded-pill border-2 border-line-strong border-t-primary" />
          Writing more as it goes · {episode.progress ?? 0}%
        </div>
      )}
    </div>
  )

  function paragraph({ line, index: i }: { line: Line; index: number }) {
    return (
      <Fragment key={`${line.start}-${i}`}>
        {i === offerIndex && offer && offer.node}
        <article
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
      </Fragment>
    )
  }
}

/** An Ad break in the Transcript: a folded grey bar "Ad · 1:50". Click it to open the words. **Not an ad** turns it
 * back into normal talk. */
function AdBar({
  ad,
  onNotAd,
  jump,
  children,
}: {
  ad: AdBreak
  onNotAd: (start: number) => void
  /** The video just jumped to a line inside this Ad break (a ▶ or Search): it opens, so that line can be shown. */
  jump: { seconds: number } | null
  children: ReactNode
}) {
  const [open, setOpen] = useState(jump !== null)
  const [lastJump, setLastJump] = useState(jump)
  if (jump !== lastJump) {
    setLastJump(jump)
    if (jump) setOpen(true)
  }
  return (
    <div className="mb-para">
      <div className="flex items-center gap-note-gap rounded-lg px-step-x py-step-y text-meta text-muted-foreground ad-stripes">
        <button aria-expanded={open} onClick={() => setOpen(!open)} className="flex items-center gap-note-gap">
          <ChevronRight aria-hidden className={cn('size-icon-sm transition-transform', open && 'rotate-90')} />
          <span>
            <b className="font-semibold text-foreground">Ad</b> · {clock(ad.end - ad.start)}
          </span>
        </button>
        <button onClick={() => onNotAd(ad.start)} className="ml-auto font-medium text-primary">
          Not an ad
        </button>
      </div>
      {open && <div className="mt-para">{children}</div>}
    </div>
  )
}

/** After Not an ad: the Summary was written without that stretch, so offer to write it again. */
function RewriteOffer({ canRewrite, onRewrite }: { canRewrite: boolean; onRewrite: () => void }) {
  return (
    <div
      role="status"
      aria-label="Not an ad"
      className="mb-para flex flex-wrap items-center gap-note-gap rounded-lg bg-soft px-step-x py-step-y text-meta"
    >
      <Sparkles aria-hidden className="size-icon-sm shrink-0 text-primary" />
      <span className="min-w-0 flex-1 text-muted-foreground">
        It's normal talk now. The Summary was written without it.
      </span>
      <Button size="sm" disabled={!canRewrite} onClick={onRewrite} className="h-small-button-height px-small-button-x">
        Rewrite Summary
      </Button>
    </div>
  )
}

function SpeakerMark({ transcript, id }: { transcript: Transcript; id: string }) {
  const name = speakerName(transcript.speakers, id)
  const number = unnamed(transcript.speakers, id).replace('Speaker ', '')
  return (
    <span className="inline-flex h-speaker-height items-center gap-1.5 rounded-pill bg-card2 pr-speaker-right pl-speaker-left text-meta font-medium">
      <i aria-hidden className="grid size-avatar place-items-center rounded-pill bg-speaker text-avatar font-bold text-primary-foreground not-italic">
        {number}
      </i>
      {name}
    </span>
  )
}

/** "Speaker names guessed by AI: Dwarkesh (host) · Paul (guest)" with Looks right / Edit (spec §6.5). Shown while the
 * AI named someone and the user hasn't said the names are right yet. */
function NamesBar({
  transcript,
  onConfirm,
  onEdit,
}: {
  transcript: Transcript
  onConfirm: () => Promise<boolean>
  onEdit: () => void
}) {
  const [failed, setFailed] = useState(false)
  const { speakers } = transcript
  if (!transcript.done || !speakers.some((s) => s.name) || speakers.every((s) => s.confirmed)) return null
  const guessed = speakers
    .map((s) => speakerName(speakers, s.id) + (s.name && s.role ? ` (${s.role})` : ''))
    .join(' · ')
  return (
    <div
      role="status"
      aria-label="Speaker names"
      className="mb-para flex flex-wrap items-center gap-note-gap rounded-lg bg-soft px-step-x py-step-y text-meta"
    >
      <Sparkles aria-hidden className="size-icon-sm shrink-0 text-primary" />
      <span className="min-w-0 flex-1">
        <span className="text-muted-foreground">Speaker names guessed by AI: </span>
        {guessed}
      </span>
      <Button
        size="sm"
        onClick={async () => setFailed(!(await onConfirm()))}
        className="h-small-button-height px-small-button-x"
      >
        Looks right
      </Button>
      <Button size="sm" variant="ghost" onClick={onEdit} className="h-small-button-height px-small-button-x">
        Edit
      </Button>
      {failed && <SaveFailed />}
    </div>
  )
}

function SaveFailed() {
  return <p className="basis-full text-meta text-destructive">Pod_Convo couldn't save the names. Try again.</p>
}

/** Name each Speaker. Giving two the same name merges them into one. Empty: back to "Speaker N". Only the names the
 * user changed are sent, so an AI guess that lands while the form is open is kept. */
function SpeakerEditor({ id, speakers, onDone }: { id: string; speakers: Speaker[]; onDone: () => void }) {
  const [opened] = useState(() => Object.fromEntries(speakers.map((s) => [s.id, s.name ?? ''])))
  const [names, setNames] = useState(opened)
  const [saving, setSaving] = useState(false)
  const [failed, setFailed] = useState(false)
  return (
    <form
      aria-label="Edit Speaker names"
      onSubmit={async (event) => {
        event.preventDefault()
        setSaving(true)
        const changed = Object.fromEntries(Object.entries(names).filter(([speaker, name]) => name !== opened[speaker]))
        const seen = Object.fromEntries(Object.entries(opened).map(([speaker, name]) => [speaker, name || null]))
        const saved = await nameSpeakers(id, changed, seen)
        setSaving(false)
        setFailed(!saved)
        if (saved) onDone()
      }}
      className="mt-ehead-meta flex flex-col gap-note-gap rounded-lg bg-soft px-step-x py-step-y"
    >
      {speakers.map((speaker) => (
        <label key={speaker.id} className="flex items-center gap-note-gap text-meta">
          <span className="w-speaker-label shrink-0 text-muted-foreground">{unnamed(speakers, speaker.id)}</span>
          <Input
            value={names[speaker.id] ?? ''}
            placeholder={unnamed(speakers, speaker.id)}
            onChange={(event) => setNames({ ...names, [speaker.id]: event.target.value })}
            className="h-small-button-height"
          />
        </label>
      ))}
      <div className="flex items-center gap-note-gap">
        <Button type="submit" size="sm" disabled={saving} className="h-small-button-height px-small-button-x">
          Save
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onDone} className="h-small-button-height px-small-button-x">
          Cancel
        </Button>
        <span className="text-meta text-muted-foreground">Give two Speakers the same name to merge them.</span>
      </div>
      {failed && <SaveFailed />}
    </form>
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
