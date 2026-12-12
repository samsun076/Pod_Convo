import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import { FakeSource } from '../test-fakes'

/** Stands in for the server (the network edge). */
let library: Record<string, unknown>[]
let problems: unknown[]
let posted: string[]

const base = {
  id: '1bR0gtecoHU',
  title: 'Databricks CEO: AGI Is Already Here',
  show: 'All-In Podcast',
  duration: 3726,
  status: 'in_line',
  step: null,
  progress: null,
  note: null,
  steps_done: [],
  error: null,
  can_cancel: true,
  warning: null,
}
/** A finished Episode too, so Home shows its normal cards (not the first-Episode view). */
const done = { ...base, id: 'doneVideo01', title: 'Done Episode', show: 'Acquired', status: 'ready', can_cancel: false }
const failed = {
  ...base,
  status: 'failed',
  step: 'audio',
  error: {
    message: 'YouTube blocked the download.',
    advice: 'Wait a bit, then Retry.',
    details: "ERROR: Sign in to confirm you're not a bot.",
  },
}

beforeEach(() => {
  library = [base, done]
  problems = []
  posted = []
  location.hash = ''
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const reply = (status: number, body: unknown) =>
      new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
    if (url.endsWith('/opened')) return reply(200, {}) // the Hub notes it was opened
    if (init?.method === 'POST') {
      posted.push(url)
      if (url.endsWith('/retry')) return reply(200, { episode: { ...base, step: 'audio' } })
      if (url.endsWith('/cancel')) return reply(200, {})
    }
    if (url === '/api/problems') return reply(200, { problems })
    if (url === '/api/episodes') return reply(200, { episodes: library })
    const one = library.find((e) => url === `/api/episodes/${e.id}`)
    return one ? reply(200, { episode: one }) : reply(404, {})
  })
})

afterEach(() => vi.unstubAllGlobals())

const emit = (type: string, data: unknown) => act(() => FakeSource.emit(type, data))

test('a working card shows the current step and % and follows live updates', async () => {
  render(<App />)
  const card = await screen.findByRole('article', { name: base.title })
  expect(card).toHaveTextContent('In line')

  emit('episode', { ...base, status: 'working', step: 'audio', progress: 46 })
  expect(card).toHaveTextContent('Getting the audio · 46%')
  expect(within(card).getByRole('progressbar')).toHaveAttribute('aria-valuenow', '46')

  emit('episode', { ...base, status: 'waiting', step: 'audio' })
  expect(card).toHaveTextContent('Waiting for internet…')
})

test('while the speech model downloads, the card says so with its %', async () => {
  render(<App />)
  const card = await screen.findByRole('article', { name: base.title })

  emit('episode', { ...base, status: 'working', step: 'transcript', progress: 40, note: 'Downloading the speech model' })
  expect(card).toHaveTextContent('Downloading the speech model · 40%')

  emit('episode', { ...base, status: 'working', step: 'transcript', progress: 3, note: null })
  expect(card).toHaveTextContent('Making the Transcript · 3%')
})

test('a failed card turns red with Retry, which puts it back in line', async () => {
  library = [failed, done]
  render(<App />)
  const card = await screen.findByRole('article', { name: base.title })
  expect(card).toHaveTextContent('YouTube blocked the download.')

  fireEvent.click(within(card).getByRole('button', { name: 'Retry' }))
  expect(await within(card).findByText(/In line/)).toBeInTheDocument()
  expect(posted).toEqual(['/api/episodes/1bR0gtecoHU/retry'])
  expect(location.hash).toBe('') // Retry doesn't open the Hub
})

test('the Hub shows the steps, the full error and Show details', async () => {
  library = [failed]
  location.hash = '#/episode/1bR0gtecoHU'
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'YouTube blocked the download.' })).toBeInTheDocument()
  expect(screen.getByText('Wait a bit, then Retry.')).toBeInTheDocument()
  expect(screen.getByText("ERROR: Sign in to confirm you're not a bot.")).toBeInTheDocument()
  const steps = screen.getByRole('list', { name: 'Steps' })
  expect(within(steps).getAllByRole('listitem').map((s) => s.textContent)).toEqual([
    "Get the audioDidn't finish",
    'Make the Transcript',
    'Find who is speaking',
    'Write the Summary',
  ])
})

test('the Hub ticks the finished steps', async () => {
  library = [{ ...base, status: 'working', step: 'transcript', progress: 46, steps_done: ['audio'] }]
  location.hash = '#/episode/1bR0gtecoHU'
  render(<App />)
  const steps = await screen.findByRole('list', { name: 'Steps' })
  expect(within(steps).getAllByRole('listitem').map((s) => s.textContent)).toEqual([
    'Get the audioDone',
    'Make the Transcript46% · about 20 s left',
    'Find who is speakingAbout 10 s',
    'Write the SummaryAbout 40 s',
  ])
  expect(within(steps).getAllByRole('img', { name: 'Done' })).toHaveLength(1)
})

test('Cancel in the Hub stops the Episode and goes back Home', async () => {
  library = [{ ...base, status: 'working', step: 'audio', progress: 10 }, done]
  location.hash = '#/episode/1bR0gtecoHU'
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }))
  library = []
  emit('episode_removed', { id: base.id })
  expect(await screen.findByRole('heading', { name: 'What are we talking about tonight?' })).toBeInTheDocument()
  expect(posted).toEqual(['/api/episodes/1bR0gtecoHU/cancel'])
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
})

test('a failed yt-dlp update shows as a banner until it is fixed', async () => {
  problems = [{ id: 'ytdlp_update', message: "Pod_Convo couldn't update its YouTube downloader.", advice: 'Downloads may fail until it can.', details: 'no network' }]
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent("Pod_Convo couldn't update its YouTube downloader.")
  emit('problems', { problems: [] })
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('a Chat with no Transcript because the Episode broke says to Retry on the left', async () => {
  library = [failed]
  location.hash = '#/episode/1bR0gtecoHU'
  render(<App />)
  const chat = await screen.findByRole('region', { name: 'Chat' })
  expect(await within(chat).findByRole('heading', { name: 'No Chat for this Episode yet.' })).toBeInTheDocument()
  expect(chat).toHaveTextContent('Chat needs the Transcript. Retry on the left.')
})

test('a failed Episode can still be cancelled from its Hub', async () => {
  library = [failed]
  location.hash = '#/episode/1bR0gtecoHU'
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }))
  await act(async () => {})
  expect(posted).toEqual(['/api/episodes/1bR0gtecoHU/cancel'])
})

test('one toast fires when an Episode breaks, on any page', async () => {
  render(<App />)
  await screen.findByRole('article', { name: base.title })
  emit('episode', { ...base, status: 'working', step: 'audio', progress: 10 }) // it was being made…
  emit('episode', failed) // …then it broke
  const toast = screen.getByRole('status')
  expect(toast).toHaveTextContent("Didn't finish: YouTube blocked the download.")

  fireEvent.click(within(toast).getByRole('button', { name: 'Open it' }))
  expect(location.hash).toBe('#/episode/1bR0gtecoHU')
})

test('opening a failed Episode does not toast it again, in its Hub or back Home', async () => {
  library = [failed, done]
  location.hash = '#/episode/1bR0gtecoHU'
  render(<App />)
  await screen.findByRole('button', { name: 'Cancel' })
  emit('episode', failed) // the Hub said it was opened: the same failed card comes back
  expect(screen.queryByRole('status')).not.toBeInTheDocument()

  location.hash = ''
  await screen.findByRole('article', { name: base.title })
  emit('episode', failed)
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

test('no failed toast in its own Hub opened as "Already in your library"', async () => {
  library = [{ ...base, status: 'working', step: 'audio', progress: 10 }, done]
  location.hash = '#/episode/1bR0gtecoHU/already'
  render(<App />)
  await screen.findByText('Already in your library')
  emit('episode', { ...base, status: 'working', step: 'audio', progress: 20 })
  emit('episode', failed)
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

test('a window that never saw the Episode change does not toast its failed card', async () => {
  library = [failed, done]
  render(<App />)
  await screen.findByRole('article', { name: base.title })
  emit('episode', failed) // another window opened its Hub: the same failed card comes again
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

test('a window opened while the Episode works toasts when it breaks, with no live update before', async () => {
  const finding = { ...base, status: 'working', step: 'speakers', progress: 50, steps_done: ['audio', 'transcript'], can_cancel: false }
  library = [finding, done]
  render(<App />)
  await screen.findByRole('article', { name: base.title })
  emit('episode', { ...failed, step: 'speakers', steps_done: ['audio', 'transcript'], can_cancel: false })
  expect(screen.getByRole('status')).toHaveTextContent("Didn't finish: YouTube blocked the download.")
})
