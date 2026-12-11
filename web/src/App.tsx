import { EpisodeToast } from './components/EpisodeToast'
import { ProblemBanner } from './components/ProblemBanner'
import { Search } from './components/Search'
import { useEffect } from 'react'
import { getSetup } from './lib/api'
import { openSetup, useRoute } from './lib/route'
import { useServerGone } from './lib/stopped'
import { Home } from './screens/Home'
import { Hub } from './screens/Hub'
import { Settings } from './screens/Settings'
import { Setup } from './screens/Setup'
import { Stopped } from './screens/Stopped'

export function App() {
  const route = useRoute()
  const gone = useServerGone()
  useEffect(() => {
    // The first open shows the Setup page (spec §4) before anything else, whatever page it opened on.
    void getSetup().then((setup) => {
      if (setup?.show && location.hash !== '#/setup') openSetup()
    })
  }, [])
  if (gone) return <Stopped />
  const hub = route.screen === 'hub'
  // The Hub fills the window (its panes scroll inside); Home and Settings scroll as a page.
  return (
    <div className={hub ? 'flex h-dvh flex-col' : undefined}>
      <ProblemBanner />
      {route.screen === 'hub' ? (
        <Hub key={route.id} id={route.id} already={route.already} moment={route.at === null ? null : route} />
      ) : route.screen === 'settings' ? (
        <Settings />
      ) : route.screen === 'setup' ? (
        <Setup />
      ) : (
        <Home />
      )}
      <EpisodeToast />
      <Search />
    </div>
  )
}
