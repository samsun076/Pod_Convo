import { Play } from 'lucide-react'
import { useId, useState } from 'react'
import { createPortal } from 'react-dom'
import { clock } from '@/lib/format'
import type { Player } from '@/lib/player'
import { cn } from '@/lib/utils'

/**
 * A tiny mono ▶ pill: click plays the video from that moment. With a `quote`, hovering (or focusing) it shows the
 * Speaker and the quote. The box floats over everything, so a scrolling pane never cuts it off.
 */
export function TimeChip({
  seconds,
  player,
  speaker,
  quote,
}: {
  seconds: number
  player: Player
  speaker?: string
  quote?: string
}) {
  const at = clock(seconds)
  const tip = useId()
  const [near, setNear] = useState<DOMRect | null>(null) // where the chip is, while hovered
  const show = (event: { currentTarget: HTMLElement }) => {
    if (quote) setNear(event.currentTarget.getBoundingClientRect())
  }
  const hide = () => setNear(null)
  const below = near !== null && near.top < window.innerHeight / 3
  return (
    <>
      <button
        aria-label={`Play from ${at}`}
        aria-describedby={near ? tip : undefined}
        onClick={() => player.seek(seconds)}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        className="inline-flex h-chip-height items-center gap-0.5 rounded-chip bg-chip pr-chip-right pl-chip-left font-mono text-chip font-medium whitespace-nowrap text-chip-foreground hover:bg-primary hover:text-primary-foreground"
      >
        <Play aria-hidden className="size-chip-icon fill-current" />
        {at}
      </button>
      {near &&
        createPortal(
          <span
            role="tooltip"
            id={tip}
            style={{
              // beside the chip, inside the window: above it, or below it when the chip is near the top
              left: `max(var(--spacing-tip-edge), min(${near.left}px, calc(100vw - var(--spacing-tip-width) - var(--spacing-tip-edge))))`,
              top: `calc(${below ? near.bottom : near.top}px ${below ? '+' : '-'} var(--spacing-tip-edge))`,
            }}
            className={cn(
              'pointer-events-none fixed z-50 w-tip-width rounded-lg bg-popover p-tip text-tip text-popover-foreground shadow-tip',
              !below && '-translate-y-full',
            )}
          >
            <b className="block font-semibold">{speaker}</b>“{quote}”
          </span>,
          document.body,
        )}
    </>
  )
}
