import { useEffect, useState } from 'react'

/** Where the app is: Home, or one Episode's Hub. Kept in the URL hash (#/episode/<id>). */
export type Route = { screen: 'home' } | { screen: 'hub'; id: string; already: boolean }

function read(): Route {
  const match = location.hash.match(/^#\/episode\/([^/]+)(\/already)?$/)
  return match ? { screen: 'hub', id: decodeURIComponent(match[1]), already: !!match[2] } : { screen: 'home' }
}

export function openHub(id: string, already = false) {
  location.hash = `#/episode/${encodeURIComponent(id)}${already ? '/already' : ''}`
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
