/** "1 h 02 m", or "42 m" under an hour. */
export function length(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.round((seconds % 3600) / 60)
  return h ? `${h} h ${String(m).padStart(2, '0')} m` : `${m} m`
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
  if (episode.status === 'working') {
    const doing = episode.note || (STEPS.find(([id]) => id === episode.step)?.[2] ?? 'Working')
    return episode.progress === null ? doing : `${doing} · ${episode.progress}%`
  }
  return STATUS[episode.status] ?? episode.status
}
