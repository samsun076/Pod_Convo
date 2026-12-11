import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'
import { ErrorDetails } from './ErrorDetails'

/**
 * The one way every error reads (spec §12): what happened (one plain sentence), what to do (one sentence), one main
 * button, and a folded **Show details** with the raw text and **Copy**. `wait`: not broken, just waiting (an AI to be
 * signed in or set up, a usage limit): calm instead of red.
 */
export function ErrorMessage({
  icon,
  message,
  advice,
  button,
  details,
  wait = false,
  heading = true,
  className,
}: {
  icon: ReactNode
  message: string
  advice?: string
  button?: ReactNode
  details?: string
  wait?: boolean
  heading?: boolean // a heading of its own (the Hub), or a plain line (inline in a Chat)
  className?: string
}) {
  const Title = heading ? 'h2' : 'p'
  return (
    <section
      role={wait ? 'status' : undefined}
      aria-label={message}
      className={cn('rounded-xl p-error-pad', wait ? 'bg-soft shadow-wait' : 'bg-red-soft shadow-error', className)}
    >
      <Title className={cn('flex items-center gap-note-gap', heading ? 'font-display text-error-title' : 'font-semibold')}>
        {icon}
        {message}
      </Title>
      {advice && <p className="mt-meta-gap text-muted-foreground">{advice}</p>}
      {button && <div className="mt-error-gap flex items-center gap-note-gap">{button}</div>}
      {details && <ErrorDetails details={details} />}
    </section>
  )
}
