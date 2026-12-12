import type { Look } from './api'

/**
 * Light or dark (Settings › Look): System follows the Mac's setting, live. `?theme=light|dark` in the URL forces one
 * (handy for screenshots). The last Look is also kept in this browser, so the page starts in it before the server
 * answers.
 */
const KEPT = 'pod_convo_look'
let look: Look = kept()

function kept(): Look {
  try {
    const value = localStorage.getItem(KEPT)
    return value === 'light' || value === 'dark' ? value : 'system'
  } catch {
    return 'system'
  }
}

function apply() {
  const forced = new URLSearchParams(location.search).get('theme')
  const system = window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false
  const dark = forced ? forced === 'dark' : look === 'system' ? system : look === 'dark'
  document.documentElement.classList.toggle('dark', dark)
}

export function followTheme(): void {
  apply()
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener('change', apply)
}

export function setLook(next: Look): void {
  look = next
  try {
    localStorage.setItem(KEPT, next)
  } catch {
    // private window or blocked storage: it still applies now
  }
  apply()
}
