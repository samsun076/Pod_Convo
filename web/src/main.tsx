import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { onLive } from './lib/live'
import { followTheme } from './lib/theme'
import { App } from './App'

followTheme()

// Live updates: `hello` marks the page as connected (and keeps the one shared stream open).
onLive('hello', () => {
  document.documentElement.dataset.live = 'yes'
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
