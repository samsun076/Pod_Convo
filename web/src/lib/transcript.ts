/** The Transcript as the Hub reads it (GET /api/episodes/{id}/transcript, see docs/api.md). */
import { useCallback, useEffect, useRef, useState } from 'react'
import type { AdBreak, Episode } from './api'
import { onLive } from './live'

export type Speaker = { id: string; name: string | null; role: string | null; confirmed: boolean }
export type Line = { speaker: string; start: number; end: number; text: string }
export type Transcript = { done: boolean; speakers: Speaker[]; lines: Line[] }

const NONE: Transcript = { done: false, speakers: [], lines: [] }

export async function getTranscript(id: string): Promise<Transcript> {
  const response = await fetch(`/api/episodes/${encodeURIComponent(id)}/transcript`).catch(() => null)
  return response?.ok ? response.json() : NONE
}

/** The Transcript, fetched again while it is still being made (each time the Episode's progress moves), and when
 * its Speaker names change (a `speakers` event, or `reload()`). */
export function useTranscript(episode: Episode | null | undefined): [Transcript, () => void] {
  const [transcript, setTranscript] = useState(NONE)
  const [asked, setAsked] = useState(0) // bumped to fetch it again even once done
  const fetched = useRef(-1)
  const id = episode?.id
  const changed = episode ? `${episode.status}·${episode.step}·${episode.progress}·${episode.steps_done.length}` : ''
  const done = transcript.done
  const reload = useCallback(() => setAsked((n) => n + 1), [])
  useEffect(() => {
    if (!id) return
    return onLive<{ episode: string }>('speakers', (event) => event.episode === id && reload())
  }, [id, reload])
  useEffect(() => {
    if (!id || (done && fetched.current === asked)) return
    fetched.current = asked
    let gone = false
    getTranscript(id).then((got) => !gone && setTranscript(got))
    return () => {
      gone = true
    }
  }, [id, changed, done, asked])
  return [transcript, reload]
}

/** "Speaker 2" for S2 until a name arrives (the number never changes when another Speaker is merged away). */
export function unnamed(speakers: Speaker[], id: string): string {
  const number = /^S(\d+)$/.exec(id)?.[1]
  return `Speaker ${number ?? speakers.findIndex((s) => s.id === id) + 1}`
}

export function speakerName(speakers: Speaker[], id: string): string {
  return speakers.find((s) => s.id === id)?.name || unnamed(speakers, id)
}

/** The Transcript cut into stretches of normal talk and Ad breaks (an Ad break holds the lines that start inside it),
 * in order. Each line keeps its place (`index`) in the whole Transcript. */
export function stretches(lines: Line[], ads: AdBreak[]): { ad: AdBreak | null; lines: { line: Line; index: number }[] }[] {
  const out: { ad: AdBreak | null; lines: { line: Line; index: number }[] }[] = []
  for (const [index, line] of lines.entries()) {
    const ad = ads.find((a) => a.start <= line.start && line.start < a.end) ?? null
    const last = out.at(-1)
    if (last && last.ad === ad) last.lines.push({ line, index })
    else out.push({ ad, lines: [{ line, index }] })
  }
  return out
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
