/** "1 h 02 m", "42 m" under an hour, or "< 1 m" under a minute. */
export function length(seconds: number): string {
  if (seconds < 60) return '< 1 m'
  const h = Math.floor(seconds / 3600)
  const m = Math.round((seconds % 3600) / 60)
  return h ? `${h} h ${String(m).padStart(2, '0')} m` : `${m} m`
}

/** A moment in the Episode: "0:41", "18:40", "1:52:00" (h:mm:ss from an hour on). */
export function clock(seconds: number): string {
  const s = Math.floor(seconds)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const ss = String(s % 60).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`
}

/** The steps as the user sees them (spec §6), in order: [id, name, while working]. */
export const STEPS = [
  ['audio', 'Get the audio', 'Getting the audio'],
  ['transcript', 'Make the Transcript', 'Making the Transcript'],
  ['speakers', 'Find who is speaking', 'Finding who is speaking'],
  ['summary', 'Write the Summary', 'Writing the Summary'],
] as const

const STATUS: Record<string, string> = {
  in_line: 'In line',
  waiting: 'Waiting for internet…',
  waiting_ai: 'Summary waiting for an AI',
  failed: "Didn't finish",
  ready: 'Ready',
}

/** The words for where an Episode is: "Getting the audio · 46%", "Downloading the speech model · 40%", "In line"… */
export function statusText(episode: {
  status: string
  step: string | null
  progress: number | null
  note?: string | null
}): string {
  if (episode.status === 'waiting' && episode.note) return episode.note // "Waiting for models…"
  if (episode.status === 'working') {
    const doing = episode.note || (STEPS.find(([id]) => id === episode.step)?.[2] ?? 'Working')
    return episode.progress === null ? doing : `${doing} · ${episode.progress}%`
  }
  return STATUS[episode.status] ?? episode.status
}

/** Rough seconds per step for a 3.5 h Episode on an M4 Pro (spec §6); they scale with the Episode's length. */
const ROUGH = { audio: 45, transcript: 120, speakers: 30, summary: 120 } as Record<string, number>
const ROUGH_FOR = 3.5 * 3600

/** About how long a step takes for an Episode this long, in seconds. */
export function estimate(step: string, duration: number): number {
  return ((ROUGH[step] ?? 60) * duration) / ROUGH_FOR
}

/** The Chat lock's words (spec §9): "Chat opens in about 3 min." while the Transcript is being made, from what is left
 * of Get the audio and Make the Transcript. In line or waiting nobody knows when it starts, so no time then. */
export function chatOpens(episode: {
  status: string
  step: string | null
  progress: number | null
  steps_done: string[]
  duration: number
}): string {
  if (episode.status !== 'working') return 'Chat opens when the Transcript is done.'
  const left = ['audio', 'transcript']
    .filter((id) => !episode.steps_done.includes(id))
    .reduce((sum, id) => {
      const part = id === episode.step ? (100 - (episode.progress ?? 0)) / 100 : 1
      return sum + estimate(id, episode.duration) * part
    }, 0)
  return `Chat opens in about ${about(left)}.`
}

/** Bytes as people read them: "612 MB", "1.1 GB". */
export function size(bytes: number): string {
  return bytes < 1e9 ? `${Math.round(bytes / 1e6)} MB` : `${(bytes / 1e9).toFixed(1)} GB`
}

/** A rough wait in words: "15 s" (to the next 5 s) under a minute, else "3 min". */
export function about(seconds: number): string {
  if (seconds < 55) return `${Math.max(5, Math.ceil(seconds / 5) * 5)} s`
  return `${Math.max(1, Math.round(seconds / 60))} min`
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "2026-12-04" → "Dec 4, 2026". */
export function day(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number)
  return `${MONTHS[m - 1]} ${d}, ${y}`
}

/** When something was written (an ISO time), in local time: "Dec 3, 9:05 am". */
export function writtenAt(iso: string): string {
  const when = new Date(iso)
  const hour = when.getHours() % 12 || 12
  const minutes = String(when.getMinutes()).padStart(2, '0')
  return `${MONTHS[when.getMonth()]} ${when.getDate()}, ${hour}:${minutes} ${when.getHours() < 12 ? 'am' : 'pm'}`
}

/** When a usage limit lifts (Unix seconds): "4 pm", "4:30 pm", or "4 pm on Friday" if not today. */
export function resetTime(seconds: number, now = new Date()): string {
  const when = new Date(seconds * 1000)
  const hour = when.getHours() % 12 || 12
  const minutes = when.getMinutes() ? `:${String(when.getMinutes()).padStart(2, '0')}` : ''
  const time = `${hour}${minutes} ${when.getHours() < 12 ? 'am' : 'pm'}`
  if (when.toDateString() === now.toDateString()) return time
  return `${time} on ${when.toLocaleDateString('en-US', { weekday: 'long' })}`
}

/** A past day in words, local time: "today", "yesterday", "Monday" (this week), "Nov 21", or "Nov 21, 2025". */
export function whenDay(iso: string, now = new Date()): string {
  const when = new Date(iso)
  const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const days = Math.round((midnight(now) - midnight(when)) / 86_400_000)
  if (days <= 0) return 'today'
  if (days === 1) return 'yesterday'
  if (days < 7) return when.toLocaleDateString('en-US', { weekday: 'long' })
  const date = `${MONTHS[when.getMonth()]} ${when.getDate()}`
  return when.getFullYear() === now.getFullYear() ? date : `${date}, ${when.getFullYear()}`
}

/** "Opened today", "Opened Nov 21", or "Not opened yet". */
export function openedText(opened: string | null | undefined): string {
  return opened ? `Opened ${whenDay(opened)}` : 'Not opened yet'
}
