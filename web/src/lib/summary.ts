/** The Summary as the Hub reads it (GET /api/episodes/{id}/summary, see docs/api.md). */
import { useEffect, useState } from 'react'
import { getSummary, type Episode, type Summary } from './api'
import { onLive } from './live'

/** The Episode's Summary, or null while there is none. Fetched again once Write the Summary is done, and when
 * Speaker names change (they show in it). */
export function useSummary(episode: Episode | null | undefined): Summary | null {
  const [summary, setSummary] = useState<Summary | null>(null)
  const [names, setNames] = useState(0) // bumped by each `speakers` event
  const id = episode?.id
  const written = !!episode?.steps_done.includes('summary')
  useEffect(() => {
    if (!id) return
    return onLive<{ episode: string }>('speakers', (event) => event.episode === id && setNames((n) => n + 1))
  }, [id])
  useEffect(() => {
    if (!id || !written) return
    let gone = false
    getSummary(id).then((got) => !gone && setSummary(got))
    return () => {
      gone = true
    }
  }, [id, written, names])
  return summary
}
