import { Bot, Box, Check, RotateCcw, TriangleAlert } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { ErrorDetails } from '@/components/ErrorDetails'
import { Progress } from '@/components/Progress'
import { Logo, SettingsButton } from '@/components/TopBar'
import { Button } from '@/components/ui/button'
import {
  aiSignedIn,
  aiName,
  getSetup,
  listEpisodes,
  retryModels,
  setupSeen,
  thumbnailUrl,
  type ModelsState,
  type Setup as SetupData,
} from '@/lib/api'
import { about, size } from '@/lib/format'
import { onLive } from '@/lib/live'
import { openHome, openSettings } from '@/lib/route'
import { useSignIn } from '@/lib/signin'
import { cn } from '@/lib/utils'

const COLLAGE = 20 // thumbnails behind the card, at most

/**
 * The Setup page (spec §4): shown on the first open only, before Home. Three rows that tick green: Tools (nothing to
 * do), Models (downloading at once) and AI (finds `claude` / `codex`, checks sign-in). Go to Home works at once.
 */
export function Setup() {
  const [setup, setSetup] = useState<SetupData | null>(null)
  const [thumbnails, setThumbnails] = useState<string[]>([])

  useEffect(() => {
    void setupSeen() // shown once: it never comes back
    void getSetup().then(setSetup)
    void listEpisodes().then((episodes) => setThumbnails(episodes.slice(0, COLLAGE).map((e) => e.id)))
  }, [])
  useEffect(() => onLive<ModelsState>('models', (models) => setSetup((now) => now && { ...now, models })), [])

  return (
    <div className="relative flex min-h-dvh flex-col overflow-hidden">
      {thumbnails.length > 0 ? (
        <div aria-hidden className="pointer-events-none absolute inset-0">
          <div className="setup-collage absolute inset-0 grid grid-cols-5 gap-collage-gap p-collage-gap">
            {Array.from({ length: COLLAGE }, (_, i) => thumbnails[i % thumbnails.length]).map((id, i) => (
              <img key={i} src={thumbnailUrl(id)} alt="" className="aspect-video w-full rounded-xl object-cover" />
            ))}
          </div>
          <div className="setup-fade absolute inset-0" />
        </div>
      ) : (
        <div aria-hidden className="setup-glow pointer-events-none absolute inset-x-0 top-0 h-setup-glow" />
      )}
      <header className="relative flex h-top shrink-0 items-center justify-between px-top-x">
        <Logo />
        <SettingsButton />
      </header>
      <main className="relative flex flex-1 items-center justify-center p-setup-page">
        <div className="w-full max-w-setup rounded-setup bg-glass p-setup-pad shadow-setup backdrop-blur-setup backdrop-saturate-140">
          <h1 className="mb-setup-title font-display text-setup-title">Let’s get you set up.</h1>
          <p className="mb-setup-lead text-setup-lead text-muted-foreground">
            Three things. You can start using it right away; these finish on their own.
          </p>
          <ul className="flex flex-col gap-setup-rows">
            <Row name="Tools" mark={<Check className="size-icon-sm" strokeWidth={2.6} />} done
              small="yt-dlp, ffmpeg and friends are ready." end={<Done />} />
            {setup && <ModelsRow models={setup.models} />}
            {setup && <AIRow setup={setup} checkAgain={() => void getSetup().then((now) => now && setSetup(now))} />}
          </ul>
          <div className="mt-setup-go flex items-center gap-setup-go-gap">
            <Button onClick={openHome}>Go to Home</Button>
            <small className="text-settings-small text-muted-foreground">
              Transcripts work without an AI.{' '}
              <a
                href="#/settings"
                onClick={(event) => {
                  event.preventDefault()
                  openSettings()
                }}
                className="font-medium text-primary underline"
              >
                Use an API key instead
              </a>
            </small>
          </div>
        </div>
      </main>
    </div>
  )
}

function Row({ name, mark, done, on, bad, small, children, end }: {
  name: string
  mark: ReactNode
  done?: boolean
  on?: boolean
  bad?: boolean
  small: ReactNode
  children?: ReactNode
  end?: ReactNode
}) {
  return (
    <li
      aria-label={name}
      className="grid grid-cols-[var(--spacing-setup-mark-col)_1fr_auto] items-center gap-setup-row-gap rounded-xl bg-card p-setup-row shadow-hairline"
    >
      <span
        aria-hidden
        className={cn(
          'grid size-setup-mark place-items-center rounded-pill bg-card2 text-muted-foreground',
          done && 'bg-green text-primary-foreground',
          on && 'bg-soft text-primary',
          bad && 'bg-red-soft text-destructive',
        )}
      >
        {mark}
      </span>
      <div className="min-w-0">
        <b className="block font-semibold">{name}</b>
        <small className="block text-settings-small text-muted-foreground">{small}</small>
        {children}
      </div>
      {end}
    </li>
  )
}

function Done() {
  return (
    <span className="inline-flex items-center gap-meta-gap text-settings-small text-green">
      <Check aria-hidden className="size-icon-sm" />
      Done
    </span>
  )
}

function ModelsRow({ models }: { models: ModelsState }) {
  const what = 'Speech-to-text and speaker labels'
  if (models.state === 'ready') {
    return <Row name="Models" mark={<Check className="size-icon-sm" strokeWidth={2.6} />} done
      small={`${what} are ready.`} end={<Done />} />
  }
  if (models.state === 'failed') {
    return (
      <Row name="Models" mark={<TriangleAlert className="size-icon-sm" />} bad
        small={<span className="text-destructive">The models didn’t download. Check your internet, then Retry.</span>}
        end={
          <Button size="sm" variant="ghost" onClick={() => void retryModels()}
            className="h-small-button-height bg-card2 px-small-button-x">
            <RotateCcw aria-hidden className="size-icon-sm" />
            Retry
          </Button>
        }>
        <ErrorDetails details={models.error ?? ''} />
      </Row>
    )
  }
  const left = models.seconds_left === null ? '' : ` · about ${about(models.seconds_left)}`
  return (
    <Row name="Models" mark={<Box className="size-icon-sm" />} on
      small={`${what} · ${size(models.bytes_done)} of ${size(models.bytes_total)}${left}`}
      end={<span className="text-meta text-muted-foreground">{models.percent}%</span>}>
      <Progress value={models.percent} className="mt-bar-top" />
    </Row>
  )
}

function AIRow({ setup, checkAgain }: { setup: SetupData; checkAgain: () => void }) {
  // With both CLIs here, the row shows one that is signed in, if either is (else the first one found).
  const installed = setup.ais.filter((ai) => ai.installed)
  const ids = installed.map((ai) => ai.id).join(' ')
  const [preferred, setPreferred] = useState<string | null>(null)
  useEffect(() => {
    const all = ids.split(' ')
    if (all.length < 2) return
    let live = true
    void Promise.all(all.map((id) => aiSignedIn(id))).then((checks) => {
      const signedIn = all.find((_, i) => checks[i]?.signed_in)
      if (live && signedIn) setPreferred(signedIn)
    })
    return () => {
      live = false
    }
  }, [ids])
  const found = installed.find((ai) => ai.id === preferred) ?? installed[0]
  const { signedIn, signIn } = useSignIn(!!found, found?.id ?? 'claude')
  const [copied, setCopied] = useState(false)
  const mark = <Bot className="size-icon-sm" />

  if (!found) {
    return (
      <Row name="AI" mark={mark} small="No Claude or Codex on this Mac. Install Claude Code, then Check again."
        end={
          <Button size="sm" variant="ghost" onClick={checkAgain} className="h-small-button-height bg-card2 px-small-button-x">
            Check again
          </Button>
        }>
        <div className="mt-note-gap flex items-center gap-note-gap rounded-cmd bg-background px-cmd-x py-cmd-y font-mono text-cmd text-muted-foreground">
          <span className="min-w-0 truncate">{setup.install_command}</span>
          <button
            onClick={() => void navigator.clipboard.writeText(setup.install_command).then(() => setCopied(true))}
            className="ml-auto font-sans text-cmd font-medium text-primary"
          >
            {copied ? 'Copied' : 'Copy'}
          </button>
        </div>
      </Row>
    )
  }
  const name = aiName(found.id)
  if (signedIn) {
    return <Row name="AI" mark={<Check className="size-icon-sm" strokeWidth={2.6} />} done
      small={`${name} is signed in. Summaries and Chat are ready.`} end={<Done />} />
  }
  return (
    <Row name="AI" mark={mark}
      small={signedIn === false
        ? `Found ${name} on this Mac. Sign in to get Summaries and Chat.`
        : `Found ${name} on this Mac. Checking sign-in…`}
      end={signedIn === false && <Button size="sm" onClick={signIn} className="h-small-button-height px-small-button-x">Sign in</Button>}
    />
  )
}
