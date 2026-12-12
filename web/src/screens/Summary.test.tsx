import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import type { Episode, Summary } from '../lib/api'
import { FakePlayer, FakeSource, FakeYT } from '../test-fakes'

/** Stands in for the server (the network edge). */
const ready: Episode = {
  id: 'SyHM5hNPAEo',
  title: 'AIs might overthrow the government within a year',
  show: 'Dwarkesh Patel',
  duration: 5926,
  status: 'ready',
  step: null,
  progress: null,
  note: null,
  steps_done: ['audio', 'transcript', 'speakers', 'names', 'summary'],
  error: null,
  waiting_for_ai: null,
  can_cancel: false,
  warning: null,
}
const youtube = {
  url: 'https://www.youtube.com/watch?v=SyHM5hNPAEo',
  upload_date: '2026-12-04',
  description: 'Paul Christiano on how an AI takeover could happen.',
  chapters: [{ start: 0, title: 'YouTube intro chapter' }],
}
const written: Summary = {
  written: '2026-12-04T10:00:00+00:00',
  ai: 'claude',
  theme: 'The likeliest way AI goes wrong is a slow handover.',
  key_points: [
    { text: 'A takeover would look boring at first.', time: 1120, speaker_id: 'S2', speaker: 'Paul', quote: 'It looks boring.' },
  ],
  topics: [
    { start: 0, end: 221, title: 'Intro', gist: 'How it starts.' },
    { start: 221, end: 5926, title: 'An economy run by AIs', gist: 'One step at a time.' },
  ],
  guests: [{ speaker_id: 'S2', name: 'Paul Christiano', bio: 'AI safety researcher.' }],
  mentioned: Array.from({ length: 12 }, (_, i) => ({
    name: `Thing ${i + 1}`,
    kind: 'Book',
    note: null,
    url: i === 0 ? 'https://alignment.org' : null,
    time: i === 1 ? 524 : null,
    own_work: i === 0,
  })),
  quotes: [{ text: 'We hand them the keys.', time: 1142, speaker_id: 'S2', speaker: 'Paul' }],
  starters: ['Why would a takeover look boring?', 'What would change his odds?', 'What should labs do first?'],
  ad_breaks: [],
}
const older = { version: '2026-12-03-09-00-00', written: '2026-12-03T09:00:00+00:00', ai: 'claude', theme: 'An older take.' }
let episode: Episode
let summary: Summary | null
let asked: string[]

beforeEach(() => {
  episode = ready
  summary = written
  asked = []
  FakePlayer.made = []
  vi.stubGlobal('YT', FakeYT)
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    asked.push(`${init?.method ?? 'GET'} ${url}`)
    const reply = (body: unknown) =>
      new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    if (url === '/api/problems') return reply({ problems: [] })
    if (url === `/api/episodes/${episode.id}`) return reply({ episode, youtube })
    if (url === `/api/episodes/${episode.id}/summary`) return reply({ summary, older: summary ? [older] : [] })
    if (url === `/api/episodes/${episode.id}/summary/rewrite`) {
      episode = { ...episode, status: 'in_line', step: 'summary', steps_done: episode.steps_done.slice(0, -1) }
      return reply({ episode })
    }
    if (url === `/api/episodes/${episode.id}/summary/switch`) {
      const picked = { ...written, theme: older.theme, written: older.written }
      return reply({ summary: picked, older: [{ ...older, theme: written.theme, written: written.written, version: 'now' }] })
    }
    if (url === `/api/episodes/${episode.id}/transcript`) return reply({ done: true, speakers: [], lines: [] })
    if (url === '/api/claude/sign-in' || url === '/api/codex/sign-in') return reply({ signed_in: false })
    return new Response('{}', { status: 404 })
  })
  location.hash = `#/episode/${ready.id}`
})

afterEach(() => vi.unstubAllGlobals())

const part = (name: string) => screen.getByRole('region', { name })

test('the Summary tab shows the 6 parts, and its ▶ links play the moment', async () => {
  render(<App />)

  expect(await screen.findByText('The likeliest way AI goes wrong is a slow handover.')).toBeInTheDocument()
  fireEvent.click(within(part('Key points')).getByRole('button', { name: 'Play from 18:40' }))
  expect(FakePlayer.made.at(-1)!.seeks).toEqual([1120])
  const topics = within(part('Topic timeline')).getAllByRole('listitem')
  expect(topics[1]).toHaveTextContent('An economy run by AIs')
  expect(within(topics[1]).getByRole('button', { name: 'Play from 3:41' })).toBeInTheDocument()
  expect(within(topics[1]).getByRole('button', { name: 'Ask about this' })).toBeInTheDocument()
  expect(part('Guest')).toHaveTextContent('Paul ChristianoAI safety researcher.')
  expect(within(part('Mentioned')).getByRole('link', { name: 'Thing 1' })).toHaveAttribute('href', 'https://alignment.org')
  expect(part('Best quotes')).toHaveTextContent('We hand them the keys.')
  expect(within(part('Best quotes')).getByRole('button', { name: 'Play from 19:02' })).toBeInTheDocument()
  expect(screen.queryByText('YouTube intro chapter')).not.toBeInTheDocument() // chapters only until the Summary exists
})

test('Mentioned shows the top 8, then Show more and Show less', async () => {
  render(<App />)
  const mentioned = await screen.findByRole('region', { name: 'Mentioned' })

  expect(within(mentioned).getAllByRole('listitem')).toHaveLength(8)
  fireEvent.click(within(mentioned).getByRole('button', { name: 'Show more' }))
  expect(within(mentioned).getAllByRole('listitem')).toHaveLength(12)
  fireEvent.click(within(mentioned).getByRole('button', { name: 'Show less' }))
  expect(within(mentioned).getAllByRole('listitem')).toHaveLength(8)
})

test('the Guest part is hidden when there is no guest', async () => {
  summary = { ...written, guests: [] }
  render(<App />)

  await screen.findByRole('region', { name: 'Key points' })
  expect(screen.queryByRole('region', { name: 'Guest' })).not.toBeInTheDocument()
})

test('signed out, the Summary waits with Sign in and Open Settings; YouTube chapters show meanwhile', async () => {
  summary = null
  episode = {
    ...ready,
    status: 'waiting_ai',
    step: 'summary',
    steps_done: ['audio', 'transcript', 'speakers', 'names'],
    waiting_for_ai: { reason: 'signed_out', details: 'Not logged in', resets_at: null, since: 0 },
  }
  render(<App />)

  const box = await screen.findByRole('status', { name: 'Your Summary is waiting for Claude.' })
  expect(box).toHaveTextContent('Claude is signed out.')
  expect(within(box).getByRole('button', { name: 'Open Settings' })).toBeInTheDocument()
  fireEvent.click(within(box).getByRole('button', { name: 'Sign in' }))
  expect(asked).toContain('POST /api/claude/sign-in')
  expect(screen.getByText('YouTube intro chapter')).toBeInTheDocument()
})

test('waiting for a signed-out Codex, the Summary says so and Sign in goes to Codex', async () => {
  summary = null
  episode = {
    ...ready,
    status: 'waiting_ai',
    step: 'summary',
    steps_done: ['audio', 'transcript', 'speakers', 'names'],
    waiting_for_ai: { reason: 'signed_out', details: 'Not signed in', resets_at: null, since: 0, ai: 'codex' },
  }
  render(<App />)

  const box = await screen.findByRole('status', { name: 'Your Summary is waiting for Codex.' })
  expect(box).toHaveTextContent('Codex is signed out.')
  fireEvent.click(within(box).getByRole('button', { name: 'Sign in' }))
  expect(asked).toContain('POST /api/codex/sign-in')
})

test('at its usage limit, the Summary says when it will continue', async () => {
  summary = null
  const fourPm = new Date().setHours(16, 0, 0, 0) / 1000 // today
  episode = {
    ...ready,
    status: 'waiting_ai',
    step: 'summary',
    waiting_for_ai: { reason: 'usage_limit', details: '', resets_at: fourPm, since: 0 },
  }
  render(<App />)

  expect(
    await screen.findByRole('status', { name: "Claude's limit resets at 4 pm. Your Summary will continue then." }),
  ).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Sign in' })).not.toBeInTheDocument()
})

test('Rewrite writes the Summary again; the current one stays on show until the new one is written', async () => {
  render(<App />)
  await screen.findByText('The likeliest way AI goes wrong is a slow handover.')

  fireEvent.click(screen.getByRole('button', { name: 'Rewrite' }))

  expect(await screen.findByRole('button', { name: 'Rewriting…' })).toBeDisabled()
  expect(asked).toContain(`POST /api/episodes/${ready.id}/summary/rewrite`)
  expect(screen.getByText('The likeliest way AI goes wrong is a slow handover.')).toBeInTheDocument()

  summary = { ...written, theme: 'A new take.' }
  await act(async () => FakeSource.emit('episode', ready))
  expect(await screen.findByText('A new take.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Rewrite' })).toBeEnabled()
})

test('Older versions lists the other versions; picking one makes it the current Summary', async () => {
  render(<App />)
  await screen.findByText('The likeliest way AI goes wrong is a slow handover.')

  fireEvent.click(screen.getByRole('button', { name: 'Older versions · 1' }))
  fireEvent.click(within(screen.getByRole('menu')).getByRole('menuitem', { name: /An older take\./ }))

  expect(await screen.findByText('An older take.', { selector: 'p' })).toBeInTheDocument()
  expect(asked).toContain(`POST /api/episodes/${ready.id}/summary/switch`)
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()
})

test('a Rewrite that didn\'t come out right says so with Retry, over the Summary that is still there', async () => {
  episode = {
    ...ready,
    status: 'failed',
    step: 'summary',
    steps_done: ready.steps_done.slice(0, -1),
    error: { message: "The Summary didn't come out right.", advice: 'Press Retry to write it again.', details: '' },
  }
  render(<App />)

  expect(await screen.findByText('The likeliest way AI goes wrong is a slow handover.')).toBeInTheDocument()
  expect(screen.getByText("The Summary didn't come out right.")).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
})

test('a Rewrite that failed or waits for an AI leaves Older versions working; waiting, it says Rewriting…', async () => {
  episode = {
    ...ready,
    status: 'waiting_ai',
    step: 'summary',
    steps_done: ready.steps_done.slice(0, -1),
    waiting_for_ai: { reason: 'signed_out', details: '', resets_at: null, since: 0 },
  }
  render(<App />)

  expect(await screen.findByRole('button', { name: 'Rewriting…' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Older versions · 1' })).toBeEnabled()
})
