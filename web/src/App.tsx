import { FailedToast } from './components/FailedToast'
import { ProblemBanner } from './components/ProblemBanner'
import { useRoute } from './lib/route'
import { Home } from './screens/Home'
import { Hub } from './screens/Hub'

export function App() {
  const route = useRoute()
  return (
    <>
      <ProblemBanner />
      {route.screen === 'hub' ? <Hub key={route.id} id={route.id} already={route.already} /> : <Home />}
      <FailedToast />
    </>
  )
}
