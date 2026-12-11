/** "1 h 02 m", or "42 m" under an hour. */
export function length(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.round((seconds % 3600) / 60)
  return h ? `${h} h ${String(m).padStart(2, '0')} m` : `${m} m`
}

const STATUS: Record<string, string> = { in_line: 'In line' }

/** The words for an Episode's processing status. */
export function statusText(status: string): string {
  return STATUS[status] ?? status
}
