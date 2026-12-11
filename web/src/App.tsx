import { EpisodeToast } from './components/EpisodeToast'
import { ProblemBanner } from './components/ProblemBanner'
import { useRoute } from './lib/route'
import { useServerGone } from './lib/stopped'
import { Home } from './screens/Home'
import { Hub } from './screens/Hub'
import { Settings } from './screens/Settings'
import { Stopped } from './screens/Stopped'

export function App() {
  const route = useRoute()
  const gone = useServerGone()
  if (gone) return <Stopped />
  const hub = route.screen === 'hub'
  // The Hub fills the window (its panes scroll inside); Home and Settings scroll as a page.
  return (
    <div className={hub ? 'flex h-dvh flex-col' : undefined}>
      <ProblemBanner />
      {route.screen === 'hub' ? (
        <Hub key={route.id} id={route.id} already={route.already} />
      ) : route.screen === 'settings' ? (
        <Settings />
      ) : (
        <Home />
      )}
      <EpisodeToast />
    </div>
  )
}
