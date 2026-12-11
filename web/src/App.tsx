import { useEffect } from 'react'
import { FailedToast } from './components/FailedToast'
import { ProblemBanner } from './components/ProblemBanner'
import { onLive } from './lib/live'
import { useRoute } from './lib/route'
import { useServerGone } from './lib/stopped'
import { Home } from './screens/Home'
import { Hub } from './screens/Hub'
import { Stopped } from './screens/Stopped'

export function App() {
  const route = useRoute()
  const gone = useServerGone()
  // The launcher was clicked while this window is open: come forward instead of a second window.
  useEffect(() => onLive('focus', () => window.focus()), [])
  if (gone) return <Stopped />
  const hub = route.screen === 'hub'
  // The Hub fills the window (its panes scroll inside); Home scrolls as a page.
  return (
    <div className={hub ? 'flex h-dvh flex-col' : undefined}>
      <ProblemBanner />
      {hub ? <Hub key={route.id} id={route.id} already={route.already} /> : <Home />}
      <FailedToast />
    </div>
  )
}
