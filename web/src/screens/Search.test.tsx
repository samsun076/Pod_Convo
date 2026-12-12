import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import type { Episode, Summary } from '../lib/api'
import { FakePlayer, FakeYT } from '../test-fakes'

/** Stands in for the server (the network edge). */
const episode: Episode = {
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
  can_cancel: false,
  warning: null,
}
const lines = [
  { speaker: 'S1', start: 0, end: 40, text: 'So walk me through it.' },
  { speaker: 'S2', start: 41, end: 80, text: 'Honestly, I think it looks pretty boring.' },
]
const found = {
  episodes: [
    {
      id: episode.id,
      title: episode.title,
      show: episode.show,
      duration: episode.duration,
      lines: [{ start: 41, speaker: 'Paul', text: 'Honestly, I think it looks pretty boring.' }],
      more: 0,
    },
  ],
}
let searched: string[]
let summary: Summary | null
let scrolledTo: string[]

beforeEach(() => {
  searched = []
  summary = null
  scrolledTo = []
  FakePlayer.made = []
  localStorage.clear()
  vi.stubGlobal('YT', FakeYT)
  Element.prototype.scrollIntoView = function (this: Element) {
    scrolledTo.push(this.textContent ?? '')
  }
  vi.stubGlobal('fetch', async (url: string) => {
    const reply = (body: unknown) =>
      new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    if (url.startsWith('/api/search?')) {
      const words = new URL(url, 'http://x').searchParams.get('q') ?? ''
      searched.push(words)
      return reply(words === 'boring' ? found : { episodes: [] })
    }
    if (url === '/api/problems') return reply({ problems: [] })
    if (url === '/api/episodes') return reply({ episodes: [episode] })
    if (url === `/api/episodes/${episode.id}`) return reply({ episode, youtube: null })
    if (url === `/api/episodes/${episode.id}/summary` && summary) return reply({ summary, older: [] })
    if (url === `/api/episodes/${episode.id}/transcript`) return reply({ done: true, speakers: [], lines })
    return new Response('{}', { status: 404 })
  })
  location.hash = ''
})

afterEach(() => {
  vi.unstubAllGlobals()
  delete (Element.prototype as Partial<Element>).scrollIntoView
})

async function search(words: string) {
  fireEvent.keyDown(window, { key: 'k', metaKey: true })
  const box = await screen.findByRole('searchbox', { name: 'Search Episodes and Transcripts' })
  fireEvent.change(box, { target: { value: words } })
  return screen.findByRole('dialog', { name: 'Search' })
}

test('⌘K opens search; results are grouped by Episode with the lines that match', async () => {
  render(<App />)
  const dialog = await search('boring')

  const group = await within(dialog).findByRole('group', { name: episode.title })
  expect(within(group).getByText('Dwarkesh Patel', { exact: false })).toBeInTheDocument()
  expect(within(group).getByRole('button', { name: /Paul.*0:41.*pretty boring/ })).toBeInTheDocument()
  expect(searched).toContain('boring')

  fireEvent.change(within(dialog).getByRole('searchbox'), { target: { value: 'quantum' } })
  expect(await within(dialog).findByText('Nothing found for “quantum”.')).toBeInTheDocument()

  fireEvent.keyDown(within(dialog).getByRole('searchbox'), { key: 'Escape' })
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('the top-bar search button (⌘K in its tooltip) opens search too', async () => {
  render(<App />)
  const button = await screen.findByRole('button', { name: 'Search Episodes and Transcripts' })
  expect(button).toHaveAttribute('title', expect.stringContaining('⌘K'))
  fireEvent.click(button)
  expect(await screen.findByRole('searchbox', { name: 'Search Episodes and Transcripts' })).toHaveFocus()
})

test('clicking a line opens the Hub with the video at that moment and the Transcript scrolled there', async () => {
  render(<App />)
  const dialog = await search('boring')
  fireEvent.click(await within(dialog).findByRole('button', { name: /pretty boring/ }))

  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(await screen.findByRole('tab', { name: 'Transcript', selected: true })).toBeInTheDocument()
  await screen.findByText('Honestly, I think it looks pretty boring.')
  await act(async () => {})
  expect(FakePlayer.made.at(-1)?.seeks).toEqual([41])
  expect(scrolledTo.at(-1)).toContain('Honestly, I think it looks pretty boring.')
})

test('clicking an Episode opens its Hub', async () => {
  render(<App />)
  const dialog = await search('boring')
  fireEvent.click(await within(dialog).findByRole('button', { name: new RegExp(episode.title) }))

  expect(await screen.findByRole('heading', { level: 1, name: episode.title })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Summary', selected: true })).toBeInTheDocument()
})

test('a line inside an Ad break: the Ad break opens and the Transcript scrolls to the line', async () => {
  summary = {
    written: '2026-12-04T10:00:00+00:00',
    ai: 'claude',
    theme: 'A theme.',
    key_points: [],
    topics: [],
    guests: [],
    mentioned: [],
    quotes: [],
    starters: ['A?', 'B?', 'C?'],
    ad_breaks: [{ start: 41, end: 80 }],
  }
  render(<App />)
  const dialog = await search('boring')
  fireEvent.click(await within(dialog).findByRole('button', { name: /pretty boring/ }))

  await screen.findByText('Honestly, I think it looks pretty boring.')
  await act(async () => {})
  expect(screen.getByRole('button', { expanded: true })).toHaveTextContent('Ad')
  expect(FakePlayer.made.at(-1)?.seeks).toEqual([41])
  expect(scrolledTo.at(-1)).toContain('Honestly, I think it looks pretty boring.')
})
