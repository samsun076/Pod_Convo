import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { onLive } from './lib/live'
import { getSettings } from './lib/api'
import { followTheme, setLook } from './lib/theme'
import { App } from './App'

followTheme()
void getSettings().then((settings) => settings && setLook(settings.look))

// Live updates: `hello` marks the page as connected (and keeps the one shared stream open).
onLive('hello', () => {
  document.documentElement.dataset.live = 'yes'
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
