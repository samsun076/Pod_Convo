/** How Home sorts the library (spec §10). Episodes come newest added first, as the server sends them. */
import type { Episode } from './api'

export type Shelf = { show: string; url: string; episodes: Episode[] }

/** One shelf per Show, working Episodes included. Shows in the order of their newest Episode. */
export function shelves(episodes: Episode[]): Shelf[] {
  const byShow = new Map<string, Shelf>()
  for (const episode of episodes) {
    const shelf = byShow.get(episode.show) ?? { show: episode.show, url: showUrl(episode), episodes: [] }
    shelf.episodes.push(episode)
    byShow.set(episode.show, shelf)
  }
  return [...byShow.values()]
}

/** The Show on YouTube; a YouTube search for it if YouTube didn't say. */
function showUrl(episode: Episode): string {
  return episode.show_url || `https://www.youtube.com/results?search_query=${encodeURIComponent(episode.show)}`
}

/** Working first, then waiting for the internet, in line, waiting for an AI, and what broke. */
const WORKS_ORDER = ['working', 'waiting', 'in_line', 'waiting_ai', 'failed']

/** In the works: every Episode not ready yet. */
export function inTheWorks(episodes: Episode[]): Episode[] {
  return episodes
    .filter((e) => e.status !== 'ready')
    .sort(
      (a, b) =>
        WORKS_ORDER.indexOf(a.status) - WORKS_ORDER.indexOf(b.status) ||
        (a.status === 'in_line' ? (a.added ?? '').localeCompare(b.added ?? '') : 0), // next in line first
    )
}

/** Ready for you: finished and not opened since (an open while it was still working doesn't count). */
export function readyForYou(episodes: Episode[]): Episode[] {
  return episodes.filter((e) => e.status === 'ready' && !(e.opened && (!e.ready_at || e.opened >= e.ready_at)))
}

/** Pick up where you left off: the Episode opened last, if any was. */
export function pickUp(episodes: Episode[]): Episode | null {
  const opened = episodes.filter((e) => e.opened)
  return opened.reduce<Episode | null>((last, e) => (!last || e.opened! > last.opened! ? e : last), null)
}

/**
 * The very first Episode, while it is being made (not ready, not broken, and never ready before: a Rewrite or a Retry
 * after one isn't it being made): Home shows it big, with tips.
 */
export function firstEpisode(episodes: Episode[]): Episode | null {
  const [only, ...others] = episodes
  const beingMade = only && only.status !== 'ready' && only.status !== 'failed' && !only.ready_at
  return beingMade && others.length === 0 ? only : null
}

/**
 * Start here: with nothing to pick up yet, the newest Episode that is ready; else the newest being made (the one working,
 * with its step and %, before those in line or waiting); else the newest.
 */
export function startHere(episodes: Episode[]): Episode | null {
  if (pickUp(episodes)) return null
  return (
    episodes.find((e) => e.status === 'ready') ??
    episodes.find((e) => e.status === 'working') ??
    episodes.find((e) => e.status !== 'failed') ??
    episodes[0] ??
    null
  )
}
