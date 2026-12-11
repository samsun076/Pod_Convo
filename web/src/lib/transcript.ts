/** The Transcript as the Hub reads it (GET /api/episodes/{id}/transcript, see docs/api.md). */
import { useEffect, useState } from 'react'
import type { Episode } from './api'

export type Speaker = { id: string; name: string | null; role: string | null; confirmed: boolean }
export type Line = { speaker: string; start: number; end: number; text: string }
export type Transcript = { done: boolean; speakers: Speaker[]; lines: Line[] }

const NONE: Transcript = { done: false, speakers: [], lines: [] }

export async function getTranscript(id: string): Promise<Transcript> {
  const response = await fetch(`/api/episodes/${encodeURIComponent(id)}/transcript`).catch(() => null)
  return response?.ok ? response.json() : NONE
}

/** The Transcript, fetched again while it is still being made (each time the Episode's progress moves). */
export function useTranscript(episode: Episode | null | undefined): Transcript {
  const [transcript, setTranscript] = useState(NONE)
  const id = episode?.id
  const changed = episode ? `${episode.status}·${episode.step}·${episode.progress}·${episode.steps_done.length}` : ''
  const done = transcript.done
  useEffect(() => {
    if (!id || done) return
    let gone = false
    getTranscript(id).then((got) => !gone && setTranscript(got))
    return () => {
      gone = true
    }
  }, [id, changed, done])
  return transcript
}

/** "Speaker 1", "Speaker 2"… until a name arrives. */
export function speakerName(speakers: Speaker[], id: string): string {
  const index = speakers.findIndex((s) => s.id === id)
  return speakers[index]?.name || `Speaker ${index + 1}`
}

/** The paragraph playing at `time`: the last one that started by then. */
export function currentLine(lines: Line[], time: number | null): number {
  if (time === null) return -1
  let found = -1
  for (const [i, line] of lines.entries()) {
    if (line.start <= time) found = i
    else break
  }
  return found
}
