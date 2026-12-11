import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { connectEvents } from './lib/events'
import { followTheme } from './lib/theme'
import { Home } from './screens/Home'

followTheme()

// Live updates. Nothing listens yet but `hello`, which marks the page as connected.
connectEvents({
  hello: () => {
    document.documentElement.dataset.live = 'yes'
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Home />
  </StrictMode>,
)
