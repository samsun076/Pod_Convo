import { Fragment, type ReactNode } from 'react'
import { TimeChip } from '@/components/TimeChip'
import type { TimeLink } from '@/lib/api'
import type { Player } from '@/lib/player'

/** [hh:mm:ss], [h:mm:ss] or [mm:ss] in an answer: a moment in the Episode. A range ([a–b]) plays from its start. */
const TIME = /\[(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:\s*[–-]\s*[\d:]+)?\]/g

/** An answer: no bubble, reads like a clean document; its [hh:mm:ss] times are ▶ chips (with their quotes). */
export function Answer({
  text,
  links,
  player,
  className = 'text-read',
}: {
  text: string
  links?: TimeLink[]
  player: Player
  className?: string
}) {
  return (
    <div className={className}>
      {text
        .split(/\n{2,}/)
        .filter((paragraph) => paragraph.trim())
        .map((paragraph, i) => (
          <p key={i} className="mb-answer-para whitespace-pre-line">
            {withBold(paragraph, player, links)}
          </p>
        ))}
    </div>
  )
}

/** **bold** shows as bold: the AI is asked for no Markdown, but bold slips through. */
function withBold(text: string, player: Player, links?: TimeLink[]): ReactNode[] {
  return text
    .split(/\*\*(\S(?:[^*]*?\S)?)\*\*/)
    .map((part, i) =>
      i % 2 ? (
        <strong key={i} className="font-semibold">
          {withChips(part, player, links)}
        </strong>
      ) : (
        <Fragment key={i}>{withChips(part, player, links)}</Fragment>
      ),
    )
}

function withChips(text: string, player: Player, links: TimeLink[] = []): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  for (const match of text.matchAll(TIME)) {
    const [, h, m, s] = match
    const seconds = Number(h ?? 0) * 3600 + Number(m) * 60 + Number(s)
    const link = links.find((l) => Math.floor(l.time) === seconds)
    out.push(text.slice(last, match.index))
    out.push(
      <TimeChip
        key={match.index}
        seconds={link?.time ?? seconds}
        player={player}
        speaker={link?.speaker}
        quote={link?.quote}
      />,
    )
    last = match.index + match[0].length
  }
  out.push(text.slice(last))
  return out
}
