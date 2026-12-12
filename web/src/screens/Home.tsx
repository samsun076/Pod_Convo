import { Link, LoaderCircle, Plus, TriangleAlert } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { FirstEpisode, HowItWorks } from '@/components/FirstRun'
import { HomeFilters, type View } from '@/components/HomeFilters'
import { InTheWorks } from '@/components/InTheWorks'
import { ListView } from '@/components/ListView'
import { PickUp, StartHere } from '@/components/PickUp'
import { Shelf } from '@/components/Shelf'
import { Thumbnail } from '@/components/Thumbnail'
import { SearchButton } from '@/components/Search'
import { Logo, SettingsButton } from '@/components/TopBar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { addEpisode, listEpisodes, thumbnailUrl, type Episode } from '@/lib/api'
import { firstEpisode, inTheWorks, pickUp, readyForYou, shelves, startHere } from '@/lib/library'
import { onLive } from '@/lib/live'
import { openHub } from '@/lib/route'
import { cn } from '@/lib/utils'

const TOAST_MS = 6000

/** What the paste box is doing. */
type Paste =
  | { state: 'idle' }
  | { state: 'checking' }
  | { state: 'refused'; message: string }
  | { state: 'confirm'; link: string; question: string }

/** Home: the heading, the paste box (also ⌘V anywhere), and every Episode's card. */
export function Home() {
  const [link, setLink] = useState('')
  const [paste, setPaste] = useState<Paste>({ state: 'idle' })
  const [episodes, setEpisodes] = useState<Episode[]>([])
  const [loaded, setLoaded] = useState(false)
  const [toast, setToast] = useState<Episode | null>(null)
  const busy = useRef(false)
  const [show, setShow] = useState<string | null>(null)
  const [view, setView] = useView()

  const refresh = useCallback(
    () =>
      listEpisodes().then((all) => {
        setEpisodes(all)
        setLoaded(true)
      }),
    [],
  )
  useEffect(() => {
    refresh()
  }, [refresh])

  // Live: a card changes in place (or appears, newest first); a cancelled one goes.
  const upsert = useCallback(
    (changed: Episode) =>
      setEpisodes((all) =>
        all.some((e) => e.id === changed.id) ? all.map((e) => (e.id === changed.id ? changed : e)) : [changed, ...all],
      ),
    [],
  )
  useEffect(() => {
    const offChanged = onLive<Episode>('episode', upsert)
    const offRemoved = onLive<{ id: string }>('episode_removed', ({ id }) =>
      setEpisodes((all) => all.filter((e) => e.id !== id)),
    )
    return () => {
      offChanged()
      offRemoved()
    }
  }, [upsert])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), TOAST_MS)
    return () => clearTimeout(timer)
  }, [toast])

  const add = useCallback(
    async (text: string, longOk = false) => {
      const wanted = text.trim()
      if (!wanted || busy.current) return
      busy.current = true
      setLink(wanted)
      setPaste({ state: 'checking' })
      const result = await addEpisode(wanted, longOk)
      busy.current = false
      if (result.kind === 'already') return openHub(result.episode.id, true)
      if (result.kind === 'refused') return setPaste({ state: 'refused', message: result.message })
      if (result.kind === 'confirm') return setPaste({ state: 'confirm', link: wanted, question: result.question })
      setPaste({ state: 'idle' })
      setLink('')
      setToast(result.episode)
      refresh()
    },
    [refresh],
  )

  // ⌘V anywhere on Home (and pasting into the box) adds the link at once.
  useEffect(() => {
    const onPaste = (event: ClipboardEvent) => {
      const target = event.target as HTMLElement | null
      const elsewhere = target?.closest('input, textarea, [contenteditable]') && !target.closest('[data-paste-box]')
      if (elsewhere) return
      const text = event.clipboardData?.getData('text') ?? ''
      if (!text.trim()) return
      event.preventDefault()
      add(text)
    }
    document.addEventListener('paste', onPaste)
    return () => document.removeEventListener('paste', onPaste)
  }, [add])

  const last = pickUp(episodes)
  const start = startHere(episodes)
  const all = shelves(episodes)
  const first = firstEpisode(episodes)
  const glow = last ?? first ?? episodes[0]
  return (
    <div className="relative isolate">
      {/* A soft glow from the last Episode's thumbnail, at the top only; it scrolls away (spec §10). */}
      {glow && (
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-home-glow overflow-hidden home-glow">
          <img src={thumbnailUrl(glow.id)} alt="" className="size-full scale-110 object-cover blur-glow saturate-150" />
          <div className="absolute inset-0 bg-linear-to-b from-transparent to-background to-85%" />
        </div>
      )}
      <header className="sticky top-0 z-10 flex h-top items-center bg-top-glass px-top-x backdrop-blur-top backdrop-saturate-140">
        <Logo />
        <div className="ml-auto flex items-center gap-top-buttons">
          <SearchButton />
          <SettingsButton />
        </div>
      </header>
      <main className="mx-auto max-w-page px-page-x">
        <section className="pt-hero-top pb-hero-bottom text-center">
          <h1 className="mb-hero-gap font-display text-hero">What are we talking about tonight?</h1>
          <PasteBox
            link={link}
            paste={paste}
            onChange={(value) => {
              setLink(value)
              if (paste.state === 'refused') setPaste({ state: 'idle' })
            }}
            onAdd={() => add(link)}
          />
          {paste.state === 'refused' && (
            <p
              role="alert"
              className="mx-auto mt-note-top flex max-w-paste items-center justify-center gap-note-gap text-note text-destructive"
            >
              <TriangleAlert aria-hidden className="size-icon-sm shrink-0" />
              <span>
                {paste.message} <span className="text-muted-foreground">Nothing was added.</span>
              </span>
            </p>
          )}
          {paste.state === 'confirm' && (
            <div
              role="group"
              aria-label="Long Episode"
              className="mx-auto mt-note-top flex max-w-paste items-center justify-center gap-note-gap text-note"
            >
              <span>{paste.question}</span>
              <Button size="sm" onClick={() => add(paste.link, true)} className="h-small-button-height px-small-button-x">
                Add
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  setPaste({ state: 'idle' })
                  setLink('')
                }}
                className="h-small-button-height px-small-button-x"
              >
                Cancel
              </Button>
            </div>
          )}
        </section>
        {loaded && episodes.length === 0 && <HowItWorks />}
        {first && <FirstEpisode episode={first} />}
        {!first && episodes.length > 0 && (
          <HomeFilters
            shelves={all}
            total={episodes.length}
            show={show}
            onShow={setShow}
            view={view}
            onView={setView}
          />
        )}
        {!first && episodes.length > 0 && view === 'list' && (
          <ListView episodes={episodes} shelves={all} show={show} onShow={setShow} />
        )}
        {!first && view === 'grid' && (
          <>
            {episodes.length > 0 && (
              <div className="mt-top-row grid grid-cols-2 items-stretch gap-cards-gap mb-top-row-bottom">
                {last && <PickUp episode={last} />}
                {start && <StartHere episode={start} />}
                <InTheWorks works={inTheWorks(episodes)} ready={readyForYou(episodes)} onChange={upsert} />
              </div>
            )}
            {all
              .filter((shelf) => show === null || shelf.show === show)
              .map((shelf) => (
                <Shelf key={shelf.show} shelf={shelf} onChange={upsert} />
              ))}
          </>
        )}
        {toast && <AddedToast episode={toast} first={!!first} onOpen={() => openHub(toast.id)} />}
      </main>
    </div>
  )
}

function PasteBox({
  link,
  paste,
  onChange,
  onAdd,
}: {
  link: string
  paste: Paste
  onChange: (value: string) => void
  onAdd: () => void
}) {
  const checking = paste.state === 'checking'
  return (
    <form
      data-paste-box
      onSubmit={(event) => {
        event.preventDefault()
        onAdd()
      }}
      className={cn(
        'mx-auto flex h-paste-height max-w-paste items-center gap-paste-gap rounded-pill bg-glass py-paste-pad pr-paste-pad pl-paste-pad-left shadow-paste backdrop-blur-glass backdrop-saturate-140',
        paste.state === 'refused' && 'shadow-paste-bad',
      )}
    >
      <Link aria-hidden className="size-icon" strokeWidth={1.8} />
      <Input
        aria-label="YouTube link"
        aria-invalid={paste.state === 'refused' || undefined}
        placeholder="Paste a YouTube podcast link"
        value={link}
        readOnly={checking}
        onChange={(event) => onChange(event.target.value)}
        className="h-auto flex-1 rounded-none border-0 bg-transparent p-0 text-paste font-medium shadow-none focus-visible:ring-0 aria-invalid:ring-0 md:text-paste dark:bg-transparent"
      />
      <span className="whitespace-nowrap text-hint text-dim">{checking ? 'Checking…' : 'or ⌘V anywhere'}</span>
      <Button
        type="submit"
        disabled={checking}
        className="h-button-height gap-button-gap rounded-lg px-button-x text-button font-semibold has-[>svg]:px-button-x"
      >
        {checking ? (
          <LoaderCircle aria-hidden className="size-icon-sm animate-spin" strokeWidth={2.2} />
        ) : (
          <Plus aria-hidden className="size-icon-sm" strokeWidth={2.2} />
        )}
        Add
      </Button>
    </form>
  )
}

function AddedToast({ episode, first, onOpen }: { episode: Episode; first: boolean; onOpen: () => void }) {
  return (
    <div
      role="status"
      className="fixed right-toast-edge bottom-toast-edge z-20 flex max-w-toast items-center gap-toast-gap rounded-xl bg-popover py-toast-pad pr-toast-pad pl-toast-gap text-note text-popover-foreground shadow-toast"
    >
      <Thumbnail id={episode.id} className="w-toast-thumb shrink-0 rounded-sm" />
      <span>
        <b className="font-semibold">Added.</b>
        {first && <span className="text-muted-foreground"> Your first Episode is on its way.</span>}
      </span>
      <Button
        size="sm"
        variant="secondary"
        onClick={onOpen}
        className="h-small-button-height px-small-button-x"
      >
        Open it
      </Button>
    </div>
  )
}

const VIEW = 'pod_convo_home_view'

/** Grid or List, remembered in this browser. */
function useView(): [View, (view: View) => void] {
  const [view, setView] = useState<View>(() => {
    try {
      return localStorage.getItem(VIEW) === 'list' ? 'list' : 'grid'
    } catch {
      return 'grid'
    }
  })
  return [
    view,
    (next) => {
      setView(next)
      try {
        localStorage.setItem(VIEW, next)
      } catch {
        // private window or blocked storage: it still switches now
      }
    },
  ]
}
