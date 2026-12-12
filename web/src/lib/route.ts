import { useEffect, useState } from 'react'

/** Where the app is: Home, one Episode's Hub, or Settings. Kept in the URL hash (#/episode/<id>, #/settings).
 * `#/episode/<id>/at/<seconds>` opens the Hub at that moment (from Search). */
export type Route =
  | { screen: 'home' }
  | { screen: 'hub'; id: string; already: boolean; at: number | null }
  | { screen: 'settings' }
  | { screen: 'setup' }

/** Where the app is right now. */
export function currentRoute(): Route {
  return read()
}

function read(): Route {
  if (location.hash === '#/settings') return { screen: 'settings' }
  if (location.hash === '#/setup') return { screen: 'setup' }
  const match = location.hash.match(/^#\/episode\/([^/]+)(\/already|\/at\/(\d+(?:\.\d+)?))?$/)
  if (!match) return { screen: 'home' }
  const id = decodeURIComponent(match[1])
  return { screen: 'hub', id, already: match[2] === '/already', at: match[3] ? Number(match[3]) : null }
}

export function openHub(id: string, already = false) {
  location.hash = `#/episode/${encodeURIComponent(id)}${already ? '/already' : ''}`
}

/** The Hub with the video at `seconds` and the Transcript scrolled there. */
export function openMoment(id: string, seconds: number) {
  location.hash = `#/episode/${encodeURIComponent(id)}/at/${seconds}`
}

/** The moment has been shown: drop it from the address, so a reload doesn't jump again and the same moment can be
 * opened again. (No hashchange, so the Hub stays as it is.) */
export function forgetMoment(id: string) {
  history.replaceState(history.state, '', `#/episode/${encodeURIComponent(id)}`)
}

/** Settings (spec §11). */
export function openSettings() {
  location.hash = '#/settings'
}

/** The Setup page (spec §4), on the first open only. */
export function openSetup() {
  location.hash = '#/setup'
}

export function openHome() {
  location.hash = ''
}

export function useRoute(): Route {
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const update = () => setRoute(read())
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  return route
}
