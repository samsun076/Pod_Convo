/** The Summary as the Hub reads it (GET /api/episodes/{id}/summary, see docs/api.md). */
import { useCallback, useEffect, useState } from 'react'
import { getSummary, switchSummary, type Episode, type OlderSummary, type Summary } from './api'
import { onLive } from './live'

/** The Episode's Summary (null while there is none) and its older versions. Fetched again once Write the Summary is
 * done (a first Summary or a Rewrite), and when Speaker names change (they show in it). `pick` makes an older version
 * the current one. */
export function useSummary(episode: Episode | null | undefined) {
  const [summary, setSummary] = useState<Summary | null>(null)
  const [older, setOlder] = useState<OlderSummary[]>([])
  const [names, setNames] = useState(0) // bumped by each `speakers` event
  const id = episode?.id
  const written = !!episode?.steps_done.includes('summary')
  useEffect(() => {
    if (!id) return
    return onLive<{ episode: string }>('speakers', (event) => event.episode === id && setNames((n) => n + 1))
  }, [id])
  useEffect(() => {
    if (!id) return
    let gone = false
    getSummary(id).then((got) => {
      if (gone || !got) return
      setSummary(got.summary)
      setOlder(got.older)
    })
    return () => {
      gone = true
    }
  }, [id, written, names])
  const pick = useCallback(
    async (version: string) => {
      if (!id) return
      const got = await switchSummary(id, version)
      if (!got) return
      setSummary(got.summary)
      setOlder(got.older)
    },
    [id],
  )
  return { summary, older, pick }
}
