import { Play, Plus, TriangleAlert, X } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { getSettings, type Episode, type Settings } from '@/lib/api'
import { about, estimate, statusText } from '@/lib/format'
import { openHub } from '@/lib/route'
import { cn } from '@/lib/utils'
import { BigCard, BigPill } from './PickUp'

const HOW = [
  ['Paste a YouTube link', 'Any podcast Episode, even a 4-hour one.'],
  [
    'Your Mac writes the Transcript',
    'About 3 minutes for a 3-hour Episode. Who said what, with times. Nothing leaves your Mac.',
  ],
  ['Read the Summary, then ask', 'Every answer links back to the moment it was said.'],
]

/** The empty Home (first visit): how it works, in 3 boxes. */
export function HowItWorks() {
  return (
    <section aria-label="How it works" className="mt-how-top mb-how-bottom grid grid-cols-3 gap-cards-gap">
      {HOW.map(([title, text], index) => (
        <div key={title} className="flex flex-col gap-how-gap rounded-xl bg-glass p-panel shadow-hairline backdrop-blur-glass">
          <span className="mb-how-gap grid size-how-number place-items-center rounded-full bg-soft text-note font-bold text-primary">
            {index + 1}
          </span>
          <h3 className="font-display text-how">{title}</h3>
          <small className="text-note text-muted-foreground">{text}</small>
        </div>
      ))}
    </section>
  )
}

/** The first-Episode Home: the Episode as a big card, and While you wait tips. */
export function FirstEpisode({ episode }: { episode: Episode }) {
  const chatOpen = !episode.can_cancel
  return (
    <div className="mt-top-row mb-top-row-bottom grid grid-cols-2 items-stretch gap-cards-gap">
      <BigCard episode={episode} region="Your first Episode" label={`Your first Episode · ${episode.show}`}>
        {episode.status === 'working' && episode.progress !== null && (
          <div className="h-big-bar overflow-hidden rounded-pill bg-big-pill">
            <div className="h-full rounded-pill bg-primary transition-[width]" style={{ width: `${episode.progress}%` }} />
          </div>
        )}
        <small className="text-note font-medium text-big-muted">
          {sentence(
            statusText(episode) +
              (episode.status === 'working' && episode.step && episode.progress !== null && !episode.note
                ? ` · about ${about(estimate(episode.step, episode.duration) * (1 - episode.progress / 100))} left`
                : ''),
          )}{' '}
          {chatOpen ? 'Chat is open.' : "Chat opens when it's done."}
        </small>
        {episode.warning && (
          <small className="flex items-center gap-note-gap text-meta text-amber">
            <TriangleAlert aria-hidden className="size-icon-sm shrink-0" />
            {episode.warning}
          </small>
        )}
        <div className="mt-big-acts flex">
          <BigPill bright onClick={() => openHub(episode.id)}>
            <Play aria-hidden className="size-icon-xs fill-current" />
            Open it now
          </BigPill>
        </div>
      </BigCard>
      <section
        aria-label="While you wait"
        className="flex flex-col gap-panel-gap rounded-panel bg-glass p-panel shadow-hairline backdrop-blur-glass"
      >
        <h3 className="text-label-big text-muted-foreground uppercase">While you wait</h3>
        <div className="flex flex-1 flex-col justify-evenly gap-panel-gap">
          <Tip icon={<Play className="size-icon-xs" />} title="Open it now">
            See YouTube’s chapters and description while the Transcript is written.
          </Tip>
          <Tip icon={<Plus className="size-icon-xs" />} title="Paste more links">
            They wait in line and start one after another.
          </Tip>
          <Tip icon={<X className="size-icon-xs" />} title="Close the window if you like">
            Pod_Convo keeps working. A toast tells you when Chat opens.
          </Tip>
        </div>
        <AllSet />
      </section>
    </div>
  )
}

function Tip({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[var(--spacing-tip-icon)_1fr] items-start gap-row-gap">
      <i aria-hidden className="grid size-tip-icon place-items-center rounded-full bg-soft text-primary">
        {icon}
      </i>
      <div>
        <h4 className="text-tip-title font-semibold">{title}</h4>
        <small className="text-note text-muted-foreground">{children}</small>
      </div>
    </div>
  )
}

/** What is already in place: the Default AI and where Episodes go. */
/** Ends with a full stop, unless it already ends a sentence ("Waiting for models…"). */
const sentence = (text: string) => (/[.…!?]$/.test(text) ? text : `${text}.`)

function AllSet() {
  const [settings, setSettings] = useState<Settings | null>(null)
  useEffect(() => {
    getSettings().then(setSettings)
  }, [])
  if (!settings) return null
  const ai = settings.ais?.find((a) => a.id === settings.default_ai && a.set_up)
  return (
    <div className="flex flex-wrap gap-allset-gap border-t pt-allset-top text-settings-small text-muted-foreground">
      <Dot ok={!!ai}>{ai ? `${ai.name} is set up` : 'No AI yet: the Summary waits for one'}</Dot>
      <Dot ok>{`Episodes saved to ${settings.episode_folder.replace(/^\/Users\/[^/]+(?=\/|$)/, '~')}`}</Dot>
      <Dot ok={settings.models_download?.state === 'ready'}>
        {settings.models_download?.state === 'ready'
          ? 'Models ready'
          : settings.models_download?.state === 'failed'
            ? "Models didn't download: see Settings"
            : 'Models downloading'}
      </Dot>
    </div>
  )
}

function Dot({ ok, children }: { ok: boolean; children: string }) {
  return (
    <span className="inline-flex items-center gap-note-gap">
      <i aria-hidden className={cn('size-status-dot rounded-full', ok ? 'bg-green' : 'bg-amber')} />
      <span>{children}</span>
    </span>
  )
}
