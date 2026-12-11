import { Play, Settings } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { openSettings } from '@/lib/route'

/** "Pod_Convo" with its orange square, at the left of the top bar. */
export function Logo() {
  return (
    <div className="flex items-center gap-logo-gap whitespace-nowrap font-display text-logo">
      <i aria-hidden className="logo-mark grid size-logo place-items-center rounded-logo text-primary-foreground">
        <Play className="size-logo-glyph fill-current" />
      </i>
      Pod_Convo
    </div>
  )
}

/** The gear: opens Settings. On Home and in the Hub. */
export function SettingsButton() {
  return (
    <Button variant="ghost" size="icon-sm" aria-label="Settings" title="Settings" onClick={openSettings}
      className="text-muted-foreground hover:text-foreground">
      <Settings aria-hidden className="size-icon" />
    </Button>
  )
}
