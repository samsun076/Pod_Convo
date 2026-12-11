import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import type { Episode } from '../lib/api'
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
  steps_done: ['audio', 'transcript'],
  error: null,
  waiting_for_ai: null,
  can_cancel: true,
  warning: null,
}
const working = { ...ready, status: 'working', step: 'transcript', progress: 46, steps_done: ['audio'] }
const youtube = {
  url: 'https://www.youtube.com/watch?v=SyHM5hNPAEo',
  upload_date: '2026-12-04',
  description: 'Paul Christiano on how an AI takeover could happen.',
  chapters: [
    { start: 0, title: 'Intro' },
    { start: 445, title: 'Why it looks boring' },
  ],
}
const speakers = [{ id: 'S1', name: null, role: null, confirmed: false }]
const lines = [
  { speaker: 'S1', start: 0, end: 40, text: 'So walk me through it.' },
  { speaker: 'S1', start: 41, end: 80, text: 'Honestly, I think it looks pretty boring.' },
  { speaker: 'S1', start: 3725, end: 3790, text: 'Nobody has to break a rule.' },
]
let episode: Episode
let transcript: { done: boolean; speakers: typeof speakers; lines: typeof lines }

beforeEach(() => {
  episode = ready
  transcript = { done: true, speakers, lines }
  FakePlayer.made = []
  localStorage.clear()
  vi.stubGlobal('YT', FakeYT)
  vi.stubGlobal('fetch', async (url: string) => {
    const reply = (body: unknown) =>
      new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    if (url === '/api/problems') return reply({ problems: [] })
    if (url === '/api/episodes') return reply({ episodes: [episode] })
    if (url === `/api/episodes/${episode.id}`) return reply({ episode, youtube })
    if (url === `/api/episodes/${episode.id}/transcript`) return reply(transcript)
    return new Response('{}', { status: 404 })
  })
  location.hash = `#/episode/${ready.id}`
})

afterEach(() => vi.unstubAllGlobals())

const player = () => FakePlayer.made.at(-1)!

test('the Hub shows the video with its title, Show, date and length', async () => {
  render(<App />)

  expect(await screen.findByRole('heading', { name: ready.title })).toBeInTheDocument()
  expect(screen.getByText('Dwarkesh Patel · Dec 4, 2026 · 1 h 39 m')).toBeInTheDocument()
  expect(player().videoId).toBe('SyHM5hNPAEo')
  expect(screen.getByRole('tab', { name: 'Summary' })).toHaveAttribute('aria-selected', 'true')
  fireEvent.click(screen.getByRole('tab', { name: 'Kept' }))
  expect(screen.getByText('Nothing kept yet. Press Keep under any Chat answer.')).toBeInTheDocument()
})

test('clicking a time in the Transcript jumps the video there and plays; the playing paragraph is marked', async () => {
  render(<App />)
  fireEvent.click(await screen.findByRole('tab', { name: 'Transcript' }))

  const paragraphs = await screen.findAllByRole('article')
  expect(paragraphs).toHaveLength(3)
  expect(paragraphs[1]).toHaveTextContent('Speaker 1')
  expect(paragraphs[1]).toHaveTextContent('Honestly, I think it looks pretty boring.')
  fireEvent.click(within(paragraphs[1]).getByRole('button', { name: 'Play from 0:41' }))
  fireEvent.click(within(paragraphs[2]).getByRole('button', { name: 'Play from 1:02:05' }))
  expect(player().seeks).toEqual([41, 3725])
  expect(player().plays).toBe(2)

  act(() => player().playingAt(50))
  expect(paragraphs[1]).toHaveAttribute('aria-current', 'true')
  expect(paragraphs[2]).not.toHaveAttribute('aria-current')
})

test('the divider stays between 25% and 70%, is remembered, and double-click resets it to 42%', async () => {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, 1000, 800))
  const { unmount } = render(<App />)
  const divider = await screen.findByRole('separator')
  expect(divider).toHaveAttribute('aria-valuenow', '42')

  fireEvent.pointerDown(divider, { clientX: 420, pointerId: 1 })
  fireEvent.pointerMove(divider, { clientX: 950, pointerId: 1 })
  expect(divider).toHaveAttribute('aria-valuenow', '70')
  fireEvent.pointerMove(divider, { clientX: 100, pointerId: 1 })
  fireEvent.pointerUp(divider, { clientX: 100, pointerId: 1 })
  expect(divider).toHaveAttribute('aria-valuenow', '25')

  unmount()
  render(<App />)
  const again = await screen.findByRole('separator')
  expect(again).toHaveAttribute('aria-valuenow', '25')

  fireEvent.doubleClick(again)
  expect(again).toHaveAttribute('aria-valuenow', '42')
})

test('while working: the 4 steps with time estimates, Cancel, the YouTube info with ▶, and Chat locked', async () => {
  episode = working
  transcript = { done: false, speakers, lines: lines.slice(0, 1) }
  render(<App />)

  const steps = await screen.findByRole('list', { name: 'Steps' })
  expect(within(steps).getAllByRole('listitem').map((step) => step.textContent)).toEqual([
    'Get the audioDone',
    'Make the Transcript46% · about 35 s left',
    'Find who is speakingAbout 15 s',
    'Write the SummaryAbout 1 min',
  ])
  expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument()
  expect(screen.getByText(youtube.description)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Play from 7:25' }))
  expect(player().seeks).toEqual([445])
  expect(screen.getAllByText('Chat opens in about 35 s.')).toHaveLength(2) // the Chat lock, and by Cancel
})

test('while working, the Transcript tab fills in as more is heard', async () => {
  episode = working
  transcript = { done: false, speakers, lines: lines.slice(0, 1) }
  render(<App />)
  fireEvent.click(await screen.findByRole('tab', { name: 'Transcript' }))
  expect(await screen.findAllByRole('article')).toHaveLength(1)
  expect(screen.getByText('Writing more as it goes · 46%')).toBeInTheDocument()

  transcript = { done: false, speakers, lines: lines.slice(0, 2) }
  await act(async () => FakeSource.emit('episode', { ...working, progress: 60 }))

  expect(await screen.findAllByRole('article')).toHaveLength(2)
  expect(screen.getByText('Writing more as it goes · 60%')).toBeInTheDocument()
})

test('the top bar leads back Home', async () => {
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Home' }))
  expect(await screen.findByRole('article', { name: ready.title })).toBeInTheDocument()
})

test('opening the Hub tells the server, so Home can say when it was last opened', async () => {
  const posted: string[] = []
  const answer = fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (init?.method === 'POST') posted.push(url)
    return answer(url, init)
  })
  render(<App />)
  await screen.findByRole('heading', { name: ready.title })
  expect(posted).toEqual([`/api/episodes/${ready.id}/opened`])
})

test('an Episode that turns ready while its Hub is open counts as opened again', async () => {
  episode = working
  const posted: string[] = []
  const answer = fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (init?.method === 'POST') posted.push(url)
    return answer(url, init)
  })
  render(<App />)
  await screen.findByRole('heading', { name: ready.title })
  act(() => FakeSource.emit('episode', { ...working, progress: 80 }))
  act(() => FakeSource.emit('episode', ready))
  act(() => FakeSource.emit('episode', ready)) // the same ready card again: no new open
  await act(async () => {})
  expect(posted).toEqual([`/api/episodes/${ready.id}/opened`, `/api/episodes/${ready.id}/opened`])
})
