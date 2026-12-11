import { Search as SearchIcon } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { search, type Found } from '@/lib/api'
import { clock, length } from '@/lib/format'
import { openHub, openMoment } from '@/lib/route'

const OPEN = 'pod-convo:search'
const LABEL = 'Search Episodes and Transcripts'
const WAIT_MS = 150 // after the last key, before asking the server

/** Opens the search window (as ⌘K does). */
function openSearch() {
  window.dispatchEvent(new Event(OPEN))
}

/** The search box in Home's top bar (spec §10): a button that opens the search window. */
export function SearchBox() {
  return (
    <button
      onClick={openSearch}
      className="mx-auto flex h-search-box-height w-full max-w-search-box items-center gap-search-gap rounded-pill bg-glass px-search-box-x text-search text-muted-foreground shadow-paste backdrop-blur-glass"
    >
      <SearchIcon aria-hidden className="size-icon-sm shrink-0" />
      <span className="truncate">{LABEL}</span>
      <kbd aria-hidden className="ml-auto rounded-kbd px-kbd-x font-sans text-kbd text-dim shadow-keep">
        ⌘K
      </kbd>
    </button>
  )
}

/**
 * Search (⌘K, spec §14.2), anywhere in the app: type words, and Episodes whose title and Show, or Transcript lines,
 * hold them all show up, grouped by Episode. Clicking an Episode opens its Hub; clicking a line opens the Hub at that
 * moment.
 */
export function Search() {
  const [open, setOpen] = useState(false)
  useEffect(() => {
    const keys = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setOpen(true)
      }
    }
    const asked = () => setOpen(true)
    window.addEventListener('keydown', keys)
    window.addEventListener(OPEN, asked)
    return () => {
      window.removeEventListener('keydown', keys)
      window.removeEventListener(OPEN, asked)
    }
  }, [])
  return open ? <SearchWindow onClose={() => setOpen(false)} /> : null
}

function SearchWindow({ onClose }: { onClose: () => void }) {
  const [words, setWords] = useState('')
  // the last answer: what it was for, and the Episodes found (null: the search didn't work)
  const [answer, setAnswer] = useState<{ words: string; found: Found[] | null } | null>(null)
  const typed = words.trim()

  useEffect(() => {
    if (!typed) return
    const stop = new AbortController()
    const timer = setTimeout(() => {
      void search(typed, stop.signal).then((found) => {
        if (!stop.signal.aborted) setAnswer({ words: typed, found })
      })
    }, WAIT_MS)
    return () => {
      clearTimeout(timer)
      stop.abort()
    }
  }, [typed])

  const go = (open: () => void) => {
    onClose()
    open()
  }
  const shown = typed && answer ? answer : null

  return (
    <div
      className="fixed inset-0 z-50 bg-scrim px-page-x pt-search-top"
      onMouseDown={(event) => event.target === event.currentTarget && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Search"
        onKeyDown={(event) => event.key === 'Escape' && onClose()}
        className="mx-auto w-full max-w-search overflow-hidden rounded-xl bg-popover text-popover-foreground shadow-tip"
      >
        <div className="flex h-search-input items-center gap-search-gap px-search-x">
          <SearchIcon aria-hidden className="size-icon shrink-0 text-muted-foreground" />
          <input
            type="search"
            autoFocus
            aria-label={LABEL}
            placeholder={LABEL}
            value={words}
            onChange={(event) => setWords(event.target.value)}
            className="min-w-0 flex-1 bg-transparent text-search-input outline-none placeholder:text-muted-foreground [&::-webkit-search-cancel-button]:hidden"
          />
          <kbd aria-hidden className="rounded-kbd px-kbd-x font-sans text-kbd text-dim shadow-keep">
            esc
          </kbd>
        </div>
        {shown && (
          <div className="max-h-search-results overflow-auto border-t border-border pb-hit-group">
            {shown.found === null ? (
              <p className="px-hit-x pt-hit-group text-meta text-muted-foreground">Search didn't work. Try again.</p>
            ) : shown.found.length === 0 ? (
              <p className="px-hit-x pt-hit-group text-meta text-muted-foreground">Nothing found for “{shown.words}”.</p>
            ) : (
              shown.found.map((episode) => (
                <section key={episode.id} role="group" aria-label={episode.title} className="pt-hit-group">
                  <button
                    onClick={() => go(() => openHub(episode.id))}
                    className="block w-full px-hit-x py-hit-y text-left hover:bg-soft focus-visible:bg-soft focus-visible:outline-none"
                  >
                    <span className="block font-display text-hit-title">{marked(episode.title, shown.words)}</span>
                    <span className="block text-meta text-muted-foreground">
                      {marked(episode.show, shown.words)} · {length(episode.duration)}
                    </span>
                  </button>
                  {episode.lines.map((line) => (
                    <button
                      key={line.start}
                      onClick={() => go(() => openMoment(episode.id, line.start))}
                      className="flex w-full items-baseline gap-search-gap px-hit-x py-hit-y text-left hover:bg-soft focus-visible:bg-soft focus-visible:outline-none"
                    >
                      <span className="shrink-0 text-meta font-semibold">{line.speaker}</span>
                      <span className="shrink-0 rounded-chip bg-chip px-chip-left font-mono text-chip text-chip-foreground">
                        {clock(line.start)}
                      </span>
                      <span className="line-clamp-2 text-hit text-muted-foreground">{marked(line.text, shown.words)}</span>
                    </button>
                  ))}
                  {episode.more > 0 && (
                    <p className="px-hit-x py-hit-y text-meta text-muted-foreground">
                      and {episode.more} more {episode.more === 1 ? 'line' : 'lines'}
                    </p>
                  )}
                </section>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  )
}

/** `text` with every word searched for in bold. */
function marked(text: string, words: string): ReactNode {
  const each = words
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  if (!each.length) return text
  return text.split(new RegExp(`(${each.join('|')})`, 'gi')).map((part, i) =>
    i % 2 ? (
      <mark key={i} className="bg-transparent font-semibold text-foreground">
        {part}
      </mark>
    ) : (
      part
    ),
  )
}
