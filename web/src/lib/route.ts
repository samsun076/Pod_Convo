import { useEffect, useState } from 'react'

/** Where the app is: Home, one Episode's Hub, or Settings. Kept in the URL hash (#/episode/<id>, #/settings). */
export type Route =
  | { screen: 'home' }
  | { screen: 'hub'; id: string; already: boolean }
  | { screen: 'settings' }
  | { screen: 'setup' }

/** Where the app is right now. */
export function currentRoute(): Route {
  return read()
}

function read(): Route {
  if (location.hash === '#/settings') return { screen: 'settings' }
  if (location.hash === '#/setup') return { screen: 'setup' }
  const match = location.hash.match(/^#\/episode\/([^/]+)(\/already)?$/)
  return match ? { screen: 'hub', id: decodeURIComponent(match[1]), already: !!match[2] } : { screen: 'home' }
}

export function openHub(id: string, already = false) {
  location.hash = `#/episode/${encodeURIComponent(id)}${already ? '/already' : ''}`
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
