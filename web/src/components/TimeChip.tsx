import { Play } from 'lucide-react'
import { clock } from '@/lib/format'
import type { Player } from '@/lib/player'

/** A tiny mono ▶ pill: click plays the video from that moment. */
export function TimeChip({ seconds, player }: { seconds: number; player: Player }) {
  const at = clock(seconds)
  return (
    <button
      aria-label={`Play from ${at}`}
      onClick={() => player.seek(seconds)}
      className="inline-flex h-chip-height items-center gap-0.5 rounded-chip bg-chip pr-chip-right pl-chip-left font-mono text-chip font-medium whitespace-nowrap text-chip-foreground hover:bg-primary hover:text-primary-foreground"
    >
      <Play aria-hidden className="size-chip-icon fill-current" />
      {at}
    </button>
  )
}
