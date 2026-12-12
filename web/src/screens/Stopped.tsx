import { Power } from 'lucide-react'

/** The whole page while the server is gone. It comes back by itself (see useServerGone). */
export function Stopped() {
  return (
    <main className="flex h-dvh flex-col items-center justify-center gap-stopped-gap p-lock-pad text-center">
      <div className="grid size-stopped-icon place-items-center rounded-pill bg-card2 text-muted-foreground">
        <Power aria-hidden className="size-stopped-glyph" />
      </div>
      <h1 className="font-display text-stopped text-foreground">Pod_Convo stopped.</h1>
      <p className="max-w-stopped text-muted-foreground">
        Open it again from the Pod_Convo launcher in your Dock or Spotlight.
      </p>
      <p className="mt-stopped-note flex items-center gap-button-gap text-hint text-dim">
        <span aria-hidden className="size-spinner animate-spin rounded-pill border-2 border-line-strong border-t-muted-foreground" />
        This page reconnects by itself if it comes back.
      </p>
    </main>
  )
}
