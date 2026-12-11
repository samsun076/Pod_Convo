import { ChevronDown } from 'lucide-react'

/** The folded "Show details": the raw error text, with Copy. */
export function ErrorDetails({ details }: { details: string }) {
  if (!details) return null
  return (
    <details className="mt-note-top text-meta text-muted-foreground">
      <summary className="flex cursor-pointer list-none items-center gap-meta-gap">
        <ChevronDown aria-hidden className="size-icon-sm" />
        Show details
      </summary>
      <div className="relative mt-note-gap rounded-md bg-background p-details-pad">
        <button
          type="button"
          onClick={() => navigator.clipboard?.writeText(details)}
          className="absolute top-details-pad right-details-pad font-medium text-primary"
        >
          Copy
        </button>
        <pre className="font-mono text-details whitespace-pre-wrap">{details}</pre>
      </div>
    </details>
  )
}
