/** The web app's one client for Episodes (see docs/api.md). */

export type Episode = {
  id: string
  title: string
  show: string
  duration: number
  status: string
  warning: string | null
}

export type AddResult =
  | { kind: 'added'; episode: Episode }
  | { kind: 'already'; episode: Episode }
  | { kind: 'refused'; message: string }
  | { kind: 'confirm'; question: string }

const SERVER_DOWN = "Pod_Convo didn't answer. Try again in a moment."

export async function addEpisode(link: string, longOk = false): Promise<AddResult> {
  let response: Response
  try {
    response = await fetch('/api/episodes', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ link, long_ok: longOk }),
    })
  } catch {
    return { kind: 'refused', message: SERVER_DOWN }
  }
  const body = await response.json().catch(() => ({}))
  if (response.status === 201) return { kind: 'added', episode: body.episode }
  if (response.status === 200 && body.already) return { kind: 'already', episode: body.episode }
  if (response.status === 409) return { kind: 'confirm', question: body.confirm }
  return { kind: 'refused', message: body.refused ?? SERVER_DOWN }
}

export async function listEpisodes(): Promise<Episode[]> {
  const response = await fetch('/api/episodes')
  return response.ok ? (await response.json()).episodes : []
}

export async function getEpisode(id: string): Promise<Episode | null> {
  const response = await fetch(`/api/episodes/${encodeURIComponent(id)}`)
  return response.ok ? (await response.json()).episode : null
}

export const thumbnailUrl = (id: string) => `/api/episodes/${encodeURIComponent(id)}/thumbnail.jpg`
