import { ArrowLeft, Check, FolderOpen, Power, RotateCcw } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { ErrorDetails } from '@/components/ErrorDetails'
import { ErrorMessage } from '@/components/ErrorMessage'
import { Logo } from '@/components/TopBar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  changeSettings,
  getSettings,
  getSummaryPrompt,
  moveEpisodeFolder,
  retryModels,
  openLogFolder,
  quitApp,
  resetSummaryPrompt,
  saveSummaryPrompt,
  type BestModel,
  type ModelsState,
  type Settings as SettingsData,
  type SettingsAI,
  type SettingsChange,
} from '@/lib/api'
import { about, size } from '@/lib/format'
import { onLive } from '@/lib/live'
import { openHome } from '@/lib/route'
import { useSignIn } from '@/lib/signin'
import { setLook } from '@/lib/theme'
import { cn } from '@/lib/utils'

const SECTIONS = ['AI', 'Transcript', 'Summary prompt', 'Storage', 'Look', 'About'] as const
const PROMPT_SAVE_MS = 700 // the Summary prompt saves this long after the last key
const CREDIT = 'https://sponsor.ajay.app/'
const DOWNLOAD_NOTE =
  "You are responsible for what you download. Pod_Convo doesn't condone breaking YouTube's terms or copyright law."

const sectionId = (name: string) => `settings-${name.toLowerCase().replace(/ /g, '-')}`

/** Settings (spec §11): one scrolling page with a section list at the left. Every change saves by itself. */
export function Settings() {
  const [settings, setSettings] = useState<SettingsData | null>(null)
  const [on, setOn] = useState<string>(SECTIONS[0])

  useEffect(() => {
    void getSettings().then(setSettings)
  }, [])
  useEffect(
    () => onLive<BestModel>('best_model', (best) => setSettings((now) => now && { ...now, best_model: best })),
    [],
  )
  useEffect(() => onLive<ModelsState>('models', (models) => setSettings((now) => now && { ...now, models_download: models })), [])

  const change = useCallback(async (wanted: SettingsChange) => {
    setSettings((now) => now && { ...now, ...wanted, ...(wanted.models && { ais: withModels(now.ais, wanted.models) }) })
    const saved = await changeSettings(wanted)
    if (saved) setSettings(saved)
  }, [])

  const jump = (name: string) => {
    setOn(name)
    document.getElementById(sectionId(name))?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex h-top shrink-0 items-center gap-crumb-gap px-top-x">
        <Logo />
        <Button variant="ghost" size="sm" onClick={openHome}
          className="ml-auto h-small-button-height bg-card2 px-small-button-x">
          <ArrowLeft aria-hidden className="size-icon-sm" />
          Home
        </Button>
      </header>
      <div className="mx-auto grid w-full max-w-settings grid-cols-[var(--spacing-settings-nav)_1fr] gap-settings-gap px-page-x pt-settings-y pb-settings-bottom">
        <nav aria-label="Settings sections" className="sticky top-nav-top flex flex-col gap-px self-start text-button">
          {SECTIONS.map((name) => (
            <a
              key={name}
              href="#/settings"
              aria-current={on === name ? 'true' : undefined}
              onClick={(event) => {
                event.preventDefault()
                jump(name)
              }}
              className={cn(
                'rounded-md px-nav-x py-nav-y text-muted-foreground',
                on === name && 'bg-card2 font-medium text-foreground',
              )}
            >
              {name}
            </a>
          ))}
        </nav>
        <div className="min-w-0">
          <div className="mt-settings-head-top mb-settings-head-bottom">
            <h1 className="font-display text-settings-title">Settings</h1>
            <p className="mt-settings-note text-button text-muted-foreground">Changes save by themselves.</p>
          </div>
          <Group name="AI">{settings && <AISection settings={settings} change={change} />}</Group>
          <Group name="Transcript">{settings && <TranscriptSection settings={settings} change={change} />}</Group>
          <Group name="Summary prompt">
            <PromptSection />
          </Group>
          <Group name="Storage">{settings && <StorageSection settings={settings} moved={setSettings} />}</Group>
          <Group name="Look">
            {settings && (
              <Row title="Theme">
                <Segmented
                  label="Theme"
                  options={[['system', 'System'], ['light', 'Light'], ['dark', 'Dark']] as const}
                  value={settings.look}
                  onPick={(look) => {
                    setLook(look)
                    void change({ look })
                  }}
                />
              </Row>
            )}
          </Group>
          <Group name="About">{settings && <AboutSection version={settings.version} />}</Group>
        </div>
      </div>
    </div>
  )
}

function withModels(ais: SettingsAI[], models: Record<string, string>): SettingsAI[] {
  return ais.map((ai) => (models[ai.id] ? { ...ai, model: models[ai.id] } : ai))
}

function Group({ name, children }: { name: string; children: ReactNode }) {
  return (
    <section id={sectionId(name)} aria-labelledby={`${sectionId(name)}-head`} className="mb-settings-group scroll-mt-settings-y">
      <h2 id={`${sectionId(name)}-head`} className="mb-settings-group-head font-display text-settings-group">
        {name}
      </h2>
      <div className="rounded-lg shadow-hairline">{children}</div>
    </section>
  )
}

function Row({ title, small, children }: { title: ReactNode; small?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex items-center gap-row-gap border-t px-row-x py-row-y first:border-t-0">
      <div className="min-w-0 flex-1">
        <b className="block font-semibold">{title}</b>
        {small && <div className="text-settings-small text-muted-foreground">{small}</div>}
      </div>
      {children}
    </div>
  )
}

/** Two or three choices side by side (Fast / Best, System / Light / Dark). */
function Segmented<T extends string>({ label, options, value, onPick }: {
  label: string
  options: readonly (readonly [T, string])[]
  value: T
  onPick: (value: T) => void
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-lg bg-card2 p-seg-pad">
      {options.map(([id, name]) => (
        <button
          key={id}
          aria-pressed={value === id}
          onClick={() => value !== id && onPick(id)}
          className={cn(
            'rounded-md px-seg-x py-seg-y text-settings-small font-medium text-muted-foreground',
            value === id && 'bg-ink text-background shadow-seg-on',
          )}
        >
          {name}
        </button>
      ))}
    </div>
  )
}

const selectClass =
  'h-select rounded-lg bg-card2 px-select-x text-button font-medium disabled:text-muted-foreground disabled:opacity-60'

function Status({ tone, children }: { tone: 'ready' | 'off' | 'bad'; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-button-gap text-settings-small font-medium whitespace-nowrap">
      <i
        aria-hidden
        className={cn('size-status-dot rounded-pill', tone === 'ready' ? 'bg-green' : tone === 'bad' ? 'bg-destructive' : 'bg-dim')}
      />
      {children}
    </span>
  )
}

function AISection({ settings, change }: { settings: SettingsData; change: (wanted: SettingsChange) => void }) {
  return (
    <>
      <Row title="Default AI" small="Writes every Summary. New Chats start with it.">
        <select
          aria-label="Default AI"
          className={selectClass}
          value={settings.default_ai ?? ''}
          onChange={(event) => change({ default_ai: event.target.value })}
        >
          {!settings.default_ai && <option value="" disabled>None set up</option>}
          {settings.ais.map((ai) => (
            <option key={ai.id} value={ai.id} disabled={!ai.set_up}>
              {ai.set_up ? ai.name : `${ai.name} · not set up`}
            </option>
          ))}
        </select>
      </Row>
      {settings.ais.map((ai) => (
        <AIRow key={ai.id} ai={ai} change={change} />
      ))}
      <ModelsRow models={settings.models_download} />
    </>
  )
}

/** The models every Episode needs, as on the Setup page (spec §4: "the same status lives in Settings › AI"). */
function ModelsRow({ models }: { models: ModelsState }) {
  if (models.state === 'ready') {
    return <Row title="Models" small="Speech-to-text and speaker labels are ready."><Status tone="ready">Downloaded</Status></Row>
  }
  if (models.state === 'failed') {
    return (
      <Row title="Models" small={
        <span role="alert" className="block text-destructive">
          The models didn’t download. Check your internet, then Retry.
          <ErrorDetails details={models.error ?? ''} />
        </span>
      }>
        <Button size="sm" variant="ghost" onClick={() => void retryModels()} className="h-small-button-height bg-card2 px-small-button-x">
          <RotateCcw aria-hidden className="size-icon-sm" />
          Retry
        </Button>
      </Row>
    )
  }
  const left = models.seconds_left === null ? '' : ` · about ${about(models.seconds_left)}`
  return (
    <Row title="Models" small={
      <span role="status" className="block">
        Downloading speech-to-text and speaker labels · {size(models.bytes_done)} of {size(models.bytes_total)}{left}
        <span className="mt-bar-top block h-bar overflow-hidden rounded-pill bg-card2">
          <span className="block h-full bg-primary" style={{ width: `${models.percent}%` }} />
        </span>
      </span>
    }>
      <Status tone="off">{models.percent}%</Status>
    </Row>
  )
}

const LOGINS = new Set(['claude', 'codex']) // the AIs on the user's own CLI login: their sign-in is checked

/** One AI: its status (with Sign in when signed out) and its Model. */
function AIRow({ ai, change }: { ai: SettingsData['ais'][number]; change: (wanted: SettingsChange) => void }) {
  const login = ai.set_up && LOGINS.has(ai.id)
  const { signedIn, signIn } = useSignIn(login, ai.id)
  return (
    <Row title={ai.name} small={!ai.set_up ? 'Not set up yet' : login && signedIn === false ? 'Not signed in' : undefined}>
      {!ai.set_up ? (
        <Status tone="off">Not set up</Status>
      ) : login && signedIn === false ? (
        <>
          <Status tone="off">Signed out</Status>
          <Button size="sm" variant="ghost" onClick={signIn} className="h-small-button-height bg-card2 px-small-button-x">
            Sign in
          </Button>
        </>
      ) : !login || signedIn ? (
        <Status tone="ready">Ready</Status>
      ) : (
        <Status tone="off">Checking…</Status>
      )}
      <select
        aria-label={`Model for ${ai.name}`}
        className={selectClass}
        value={ai.model}
        disabled={!ai.set_up}
        onChange={(event) => change({ models: { [ai.id]: event.target.value } })}
      >
        {ai.models.map((model) => (
          <option key={model.id} value={model.id}>
            {model.name}
          </option>
        ))}
      </select>
    </Row>
  )
}

function TranscriptSection({ settings, change }: { settings: SettingsData; change: (wanted: SettingsChange) => void }) {
  const best = settings.best_model
  const showBest = settings.transcript_quality === 'best' || best.state === 'downloading'
  return (
    <Row
      title="Quality"
      small={
        <>
          Best needs a 4.3 GB download. Only new Episodes change.
          {showBest && best.state === 'downloading' && (
            <span role="status" className="mt-bar-top block">
              Downloading the Best model… {best.percent ?? 0}%
              <span className="mt-bar-top block h-bar overflow-hidden rounded-pill bg-card2">
                <span className="block h-full bg-primary" style={{ width: `${best.percent ?? 0}%` }} />
              </span>
            </span>
          )}
          {showBest && best.state === 'ready' && (
            <span className="mt-bar-top flex items-center gap-meta-gap text-green">
              <Check aria-hidden className="size-icon-sm" />
              Best model ready
            </span>
          )}
          {showBest && best.state === 'failed' && (
            <span role="alert" className="mt-bar-top block text-destructive">
              The Best model didn't download. Check your internet, then Retry.
              <ErrorDetails details={best.error ?? ''} />
            </span>
          )}
        </>
      }
    >
      {showBest && best.state === 'failed' && (
        <Button size="sm" variant="ghost" onClick={() => change({ transcript_quality: 'best' })}
          className="h-small-button-height bg-card2 px-small-button-x">
          <RotateCcw aria-hidden className="size-icon-sm" />
          Retry
        </Button>
      )}
      <Segmented
        label="Quality"
        options={[['fast', 'Fast'], ['best', 'Best']] as const}
        value={settings.transcript_quality}
        onPick={(transcript_quality) => change({ transcript_quality })}
      />
    </Row>
  )
}

function PromptSection() {
  const [prompt, setPrompt] = useState<{ prompt: string; edited: boolean } | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const unsaved = useRef<string | null>(null)

  useEffect(() => {
    void getSummaryPrompt().then(setPrompt)
  }, [])

  const save = useCallback(async () => {
    clearTimeout(timer.current)
    const text = unsaved.current
    if (text === null) return
    unsaved.current = null
    const saved = await saveSummaryPrompt(text)
    if (saved && unsaved.current === null) setPrompt((now) => now && { ...now, edited: saved.edited })
  }, [])
  useEffect(() => () => void save(), [save]) // leaving the page saves what was typed

  return (
    <>
      <Row title="What the AI is told when it writes a Summary" small="Changes only new Summaries and Rewrites.">
        <Button
          size="sm"
          variant="outline"
          disabled={!prompt?.edited}
          onClick={async () => {
            clearTimeout(timer.current)
            unsaved.current = null
            const reset = await resetSummaryPrompt()
            if (reset) setPrompt(reset)
          }}
          className="h-small-button-height bg-transparent px-small-button-x"
        >
          Reset to default
        </Button>
      </Row>
      <div className="px-row-x pb-row-y">
        <textarea
          aria-label="Summary prompt"
          value={prompt?.prompt ?? ''}
          disabled={!prompt}
          onChange={(event) => {
            const text = event.target.value
            setPrompt((now) => now && { ...now, prompt: text })
            unsaved.current = text
            clearTimeout(timer.current)
            timer.current = setTimeout(() => void save(), PROMPT_SAVE_MS)
          }}
          onBlur={() => void save()}
          className="block h-prompt-height w-full resize-y rounded-lg bg-bg2 px-prompt-x py-prompt-y font-mono text-prompt text-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
        />
      </div>
    </>
  )
}

/** The Episode folder: Move… asks for the new folder, then "Move N Episodes to …?". */
function StorageSection({ settings, moved }: { settings: SettingsData; moved: (settings: SettingsData) => void }) {
  type Moving = { state: 'idle' } | { state: 'asking'; folder: string } | { state: 'confirm'; folder: string } | { state: 'moving'; folder: string }
  const [moving, setMoving] = useState<Moving>({ state: 'idle' })
  const [error, setError] = useState<string | null>(null)
  const [leftBehind, setLeftBehind] = useState<string[]>([])
  const count = settings.episodes === 1 ? '1 Episode' : `${settings.episodes} Episodes`

  const move = async (folder: string) => {
    setMoving({ state: 'moving', folder })
    const result = await moveEpisodeFolder(folder)
    if ('error' in result) {
      setError(result.error)
      setMoving({ state: 'asking', folder })
    } else {
      moved(result.settings)
      setLeftBehind(result.leftBehind)
      setMoving({ state: 'idle' })
    }
  }
  const go = (folder: string) => {
    setError(null)
    if (!folder.trim() || folder.trim() === settings.episode_folder) return setMoving({ state: 'idle' })
    if (settings.episodes > 0) setMoving({ state: 'confirm', folder: folder.trim() })
    else void move(folder.trim())
  }

  return (
    <>
      <Row title="Episode folder" small={<span className="font-mono">{settings.episode_folder} · {count}</span>}>
        {moving.state === 'idle' && (
          <Button size="sm" variant="outline" onClick={() => setMoving({ state: 'asking', folder: settings.episode_folder })}
            className="h-small-button-height bg-transparent px-small-button-x">
            Move…
          </Button>
        )}
      </Row>
      {leftBehind.length > 0 && moving.state === 'idle' && (
        <div className="border-t px-row-x py-row-y">
          <ErrorMessage
            heading={false}
            wait
            icon={<FolderOpen aria-hidden className="size-icon shrink-0 text-primary" />}
            message={`Moved. ${leftBehind.length === 1 ? '1 old copy is' : `${leftBehind.length} old copies are`} still in the old folder.`}
            advice={`Everything is safe in the new folder. Delete the old ${leftBehind.length === 1 ? 'copy' : 'copies'} in Finder when you like.`}
            details={leftBehind.join('\n')}
          />
        </div>
      )}
      {moving.state !== 'idle' && (
        <form
          className="flex flex-wrap items-center gap-button-gap border-t px-row-x py-row-y"
          onSubmit={(event) => {
            event.preventDefault()
            if (moving.state === 'asking') go(moving.folder)
          }}
        >
          {moving.state === 'asking' ? (
            <>
              <Input
                aria-label="New Episode folder"
                autoFocus
                onFocus={(event) => event.target.select()}
                value={moving.folder}
                onChange={(event) => setMoving({ state: 'asking', folder: event.target.value })}
                className="h-small-button-height w-folder-input font-mono text-settings-small"
              />
              <Button type="submit" size="sm" className="h-small-button-height px-small-button-x">Move</Button>
              <Button type="button" size="sm" variant="ghost" onClick={() => { setError(null); setMoving({ state: 'idle' }) }}
                className="h-small-button-height px-small-button-x">
                Cancel
              </Button>
            </>
          ) : moving.state === 'confirm' ? (
            <>
              <span className="flex-1">Move {count} to {moving.folder}?</span>
              <Button type="button" size="sm" onClick={() => void move(moving.folder)} className="h-small-button-height px-small-button-x">
                Move
              </Button>
              <Button type="button" size="sm" variant="ghost" onClick={() => setMoving({ state: 'idle' })}
                className="h-small-button-height px-small-button-x">
                Cancel
              </Button>
            </>
          ) : (
            <span role="status" className="text-muted-foreground">Moving {count} to {moving.folder}…</span>
          )}
          {error && (
            <p role="alert" className="basis-full text-settings-small text-destructive">
              {error}
            </p>
          )}
        </form>
      )}
      <Row title="Log folder" small="For bug reports">
        <Button size="sm" variant="ghost" onClick={() => void openLogFolder()} className="h-small-button-height bg-card2 px-small-button-x">
          <FolderOpen aria-hidden className="size-icon-sm" />
          Open log folder
        </Button>
      </Row>
    </>
  )
}

function AboutSection({ version }: { version: string }) {
  return (
    <>
      <Row title={`Pod_Convo ${version}`} small={<>Update with <span className="font-mono">uv tool upgrade pod-convo</span></>}>
        <Button size="sm" variant="outline" onClick={() => void quitApp()} className="h-small-button-height bg-transparent px-small-button-x">
          <Power aria-hidden className="size-icon-sm" />
          Quit Pod_Convo
        </Button>
      </Row>
      <Row title="Ad breaks" small={<>Uses SponsorBlock data from <a href={CREDIT} target="_blank" rel="noreferrer" className="underline">{CREDIT}</a></>} />
      <Row title="Downloads" small={DOWNLOAD_NOTE} />
    </>
  )
}
