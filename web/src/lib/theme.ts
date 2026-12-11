/**
 * Light or dark: follows the Mac's setting, live. `?theme=light|dark` in the URL forces one
 * (handy for screenshots). Settings › Look will set this later.
 */
export function followTheme(): void {
  const forced = new URLSearchParams(location.search).get('theme')
  const system = matchMedia('(prefers-color-scheme: dark)')
  const apply = () => {
    const dark = forced ? forced === 'dark' : system.matches
    document.documentElement.classList.toggle('dark', dark)
  }
  apply()
  system.addEventListener('change', apply)
}
