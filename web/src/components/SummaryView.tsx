import { useState, type ReactNode } from 'react'
import { TimeChip } from '@/components/TimeChip'
import type { Summary } from '@/lib/api'
import { clock, day } from '@/lib/format'
import type { Player } from '@/lib/player'

const AI_NAMES: Record<string, string> = { claude: 'Claude' }
const MENTIONED_SHOWN = 8 // the top ones; the rest behind Show more…
const MENTIONED_ALL_UP_TO = 10 // …unless there are only this many

/** The 6 parts of an Episode's Summary (spec §6.6). Every ▶ plays that moment. */
export function SummaryView({ summary, player }: { summary: Summary; player: Player }) {
  return (
    <div className="flex flex-col gap-summary-gap">
      <Part title="Theme">
        <p className="font-display text-theme">{summary.theme}</p>
      </Part>
      <Part title="Key points">
        <ol className="flex flex-col">
          {summary.key_points.map((point, i) => (
            <li key={i} className="flex gap-kp-gap border-b border-border py-kp-y text-read">
              <span aria-hidden className="w-kp-num shrink-0 pt-kp-num-top font-mono text-meta text-dim">
                {i + 1}
              </span>
              <span>
                {point.text}{' '}
                <TimeChip seconds={point.time} player={player} speaker={point.speaker} quote={point.quote} />
              </span>
            </li>
          ))}
        </ol>
      </Part>
      <Part title="Topic timeline">
        <ol className="flex flex-col">
          {summary.topics.map((topic) => (
            <li
              key={topic.start}
              className="group grid grid-cols-[var(--spacing-chapter-time)_1fr] items-baseline gap-toast-gap py-chapter-y"
            >
              <span>
                <TimeChip seconds={topic.start} player={player} />
              </span>
              <span>
                <b className="text-chapter font-semibold">{topic.title}</b>
                <span className="ml-note-gap font-mono text-meta text-dim">
                  {clock(topic.start)}–{clock(topic.end)}
                </span>
                {/* Ask about this starts working with many Chats per Episode (a later ticket). */}
                <button className="ml-note-gap text-meta font-medium text-primary opacity-0 group-hover:opacity-100 focus:opacity-100">
                  Ask about this
                </button>
                {topic.gist && <small className="block text-meta text-muted-foreground">{topic.gist}</small>}
              </span>
            </li>
          ))}
        </ol>
      </Part>
      {summary.guests.length > 0 && (
        <Part title="Guest">
          <div className="flex flex-col gap-bio-gap">
            {summary.guests.map((guest, i) => (
              <div key={i} className="flex gap-bio-gap">
                <span
                  aria-hidden
                  className="grid size-bio-avatar shrink-0 place-items-center rounded-pill bg-speaker font-bold text-primary-foreground"
                >
                  {initials(guest.name)}
                </span>
                <div>
                  <b className="font-semibold">{guest.name}</b>
                  <p className="mt-meta-gap text-read">{guest.bio}</p>
                </div>
              </div>
            ))}
          </div>
        </Part>
      )}
      {summary.mentioned.length > 0 && <Mentioned items={summary.mentioned} player={player} />}
      <Part title="Best quotes">
        <div className="flex flex-col gap-quote-gap">
          {summary.quotes.map((quote, i) => (
            <figure key={i} className="border-l-2 border-primary pl-quote-x">
              <blockquote className="text-read">“{quote.text}”</blockquote>
              <figcaption className="mt-meta-gap flex items-center gap-note-gap text-meta text-muted-foreground">
                {quote.speaker}
                <TimeChip seconds={quote.time} player={player} speaker={quote.speaker} quote={quote.text} />
              </figcaption>
            </figure>
          ))}
        </div>
      </Part>
      <footer className="border-t border-border pt-kp-y text-meta text-muted-foreground">
        Written by {AI_NAMES[summary.ai] ?? summary.ai} · {day(summary.written.slice(0, 10)).replace(/, \d+$/, '')}
      </footer>
    </div>
  )
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title}>
      <h2 className="mb-label-bottom font-display text-section">{title}</h2>
      {children}
    </section>
  )
}

/** The guest's own work first, then the rest by importance: the top 8 (or all, up to 10), then Show more. */
function Mentioned({ items, player }: { items: Summary['mentioned']; player: Player }) {
  const [all, setAll] = useState(false)
  const folds = items.length > MENTIONED_ALL_UP_TO
  const shown = folds && !all ? items.slice(0, MENTIONED_SHOWN) : items
  return (
    <Part title="Mentioned">
      <ul className="flex flex-col gap-mention-gap">
        {shown.map((item, i) => (
          <li key={i} className="flex items-center gap-kp-gap rounded-lg bg-card2 px-mention-x py-mention-y">
            <span className="w-mention-kind shrink-0 text-kind wrap-anywhere text-muted-foreground uppercase">{item.kind}</span>
            <div className="min-w-0 flex-1">
              {item.url ? (
                <a href={item.url} target="_blank" rel="noreferrer" className="text-mention font-semibold hover:text-primary">
                  {item.name}
                </a>
              ) : (
                <b className="text-mention font-semibold">{item.name}</b>
              )}
              {item.note && <small className="block text-meta text-muted-foreground">{item.note}</small>}
            </div>
            {item.time !== null && <TimeChip seconds={item.time} player={player} />}
          </li>
        ))}
      </ul>
      {folds && (
        <button onClick={() => setAll(!all)} className="mt-label-bottom text-meta font-medium text-primary">
          {all ? 'Show less' : 'Show more'}
        </button>
      )}
    </Part>
  )
}

function initials(name: string): string {
  const words = name.split(/\s+/).filter(Boolean)
  return (words[0]?.[0] ?? '') + (words.length > 1 ? words.at(-1)![0] : '')
}
