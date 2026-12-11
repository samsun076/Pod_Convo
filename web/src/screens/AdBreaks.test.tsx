import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import type { Episode, Summary } from '../lib/api'
import { FakePlayer, FakeYT } from '../test-fakes'

/** Ad breaks (spec §6.6, §9): folded grey bars in the Transcript, grey "Ad" blocks in the Topic timeline. */
const ready: Episode = {
  id: '2MVPbYbZ7ao',
  title: 'An Episode with ads',
  show: 'Some Show',
  duration: 3600,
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
const transcript = {
  done: true,
  speakers: [{ id: 'S1', name: 'Host', role: 'host', confirmed: true }],
  lines: [
    { speaker: 'S1', start: 0, end: 110, text: 'Welcome to the show.' },
    { speaker: 'S1', start: 110, end: 150, text: 'This Episode is brought to you by AG1.' },
    { speaker: 'S1', start: 150, end: 220, text: 'Go to drinkag1.com slash show.' },
    { speaker: 'S1', start: 220, end: 400, text: 'Back to the conversation.' },
  ],
}
const written: Summary = {
  written: '2026-12-04T10:00:00+00:00',
  ai: 'claude',
  theme: 'A theme.',
  key_points: [],
  topics: [
    { start: 0, end: 220, title: 'Intro', gist: null },
    { start: 220, end: 400, title: 'The talk', gist: null },
  ],
  guests: [],
  mentioned: [],
  quotes: [],
  starters: ['A?', 'B?', 'C?'],
  ad_breaks: [{ start: 110, end: 220 }],
}
let asked: string[]

beforeEach(() => {
  asked = []
  FakePlayer.made = []
  vi.stubGlobal('YT', FakeYT)
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    asked.push(`${init?.method ?? 'GET'} ${url}${init?.body ? ` ${init.body}` : ''}`)
    const reply = (body: unknown) =>
      new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    if (url === '/api/problems') return reply({ problems: [] })
    if (url === `/api/episodes/${ready.id}`) return reply({ episode: ready, youtube: null })
    if (url === `/api/episodes/${ready.id}/summary`) return reply({ summary: written, older: [] })
    if (url === `/api/episodes/${ready.id}/transcript`) return reply(transcript)
    if (url === `/api/episodes/${ready.id}/ad-breaks/not-an-ad`) return reply({ summary: { ...written, ad_breaks: [] }, older: [] })
    if (url === `/api/episodes/${ready.id}/summary/rewrite`) return reply({ episode: { ...ready, status: 'in_line', step: 'summary' } })
    if (url === '/api/claude/sign-in') return reply({ signed_in: true })
    return new Response('{}', { status: 404 })
  })
  location.hash = `#/episode/${ready.id}`
})

afterEach(() => vi.unstubAllGlobals())

test('the Topic timeline shows each Ad break as a small grey Ad block', async () => {
  render(<App />)

  const timeline = await screen.findByRole('region', { name: 'Topic timeline' })
  const rows = within(timeline).getAllByRole('listitem')
  expect(rows.map((row) => row.textContent)).toEqual([
    expect.stringContaining('Intro'),
    expect.stringContaining('Ad · 1:50'),
    expect.stringContaining('The talk'),
  ])
})

test('in the Transcript, an Ad break is one folded grey bar; clicking it opens the words', async () => {
  render(<App />)
  fireEvent.click(await screen.findByRole('tab', { name: 'Transcript' }))

  const bar = await screen.findByRole('button', { name: 'Ad · 1:50' })
  expect(screen.getByText('Welcome to the show.')).toBeInTheDocument()
  expect(screen.getByText('Back to the conversation.')).toBeInTheDocument()
  expect(screen.queryByText('This Episode is brought to you by AG1.')).not.toBeInTheDocument()

  fireEvent.click(bar)

  expect(bar).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByText('This Episode is brought to you by AG1.')).toBeInTheDocument()
  expect(screen.getByText('Go to drinkag1.com slash show.')).toBeInTheDocument()
})

test('Not an ad turns it back into normal talk and offers Rewrite Summary right where the bar was', async () => {
  render(<App />)
  fireEvent.click(await screen.findByRole('tab', { name: 'Transcript' }))

  fireEvent.click(await screen.findByRole('button', { name: 'Not an ad' }))

  expect(await screen.findByText('This Episode is brought to you by AG1.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Ad · 1:50' })).not.toBeInTheDocument()
  expect(asked).toContain(`POST /api/episodes/${ready.id}/ad-breaks/not-an-ad {"start":110}`)
  const offer = screen.getByRole('status', { name: 'Not an ad' })
  const before = screen.getByText('Welcome to the show.')
  const after = screen.getByText('This Episode is brought to you by AG1.')
  expect(before.compareDocumentPosition(offer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(offer.compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Rewrite Summary' }))
  expect(asked).toContain(`POST /api/episodes/${ready.id}/summary/rewrite`)
})
