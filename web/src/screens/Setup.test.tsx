import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import { FakeSource } from '../test-fakes'

/** Stands in for the server (the network edge): the Setup page's status, sign-in and Home's Episodes. */
let setup: Record<string, unknown>
let signedIn: boolean
let episodes: unknown[]
let posted: string[]

const downloading = {
  state: 'downloading', percent: 47, bytes_done: 612_000_000, bytes_total: 1_125_636_154, seconds_left: 130, error: null,
}

beforeEach(() => {
  location.hash = ''
  signedIn = false
  episodes = []
  posted = []
  setup = {
    show: true,
    models: downloading,
    ais: [{ id: 'claude', name: 'Claude', installed: true }, { id: 'codex', name: 'Codex', installed: false }],
    install_command: 'curl -fsSL https://claude.ai/install.sh | bash',
  }
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const reply = (status: number, body: unknown) =>
      new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
    if (init?.method === 'POST') posted.push(url)
    if (url === '/api/setup') return reply(200, setup)
    if (url === '/api/claude/sign-in') return reply(200, { signed_in: signedIn })
    if (url === '/api/models/retry') return reply(200, { models: downloading })
    if (url === '/api/episodes') return reply(200, { episodes })
    if (url === '/api/problems') return reply(200, { problems: [] })
    if (url === '/api/settings') return reply(404, {})
    return reply(200, {})
  })
})

afterEach(() => vi.unstubAllGlobals())

const row = (name: string) => screen.getByRole('listitem', { name })

test('the first open shows the Setup page once, with Tools, Models and AI', async () => {
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Let’s get you set up.' })).toBeInTheDocument()
  expect(posted).toContain('/api/setup/seen') // it never comes back
  expect(within(row('Tools')).getByText('Done')).toBeInTheDocument()
  expect(within(row('Models')).getByText(/612 MB of 1.1 GB · about 2 min/)).toBeInTheDocument()
  expect(within(row('Models')).getByRole('progressbar')).toHaveAttribute('aria-valuenow', '47')
})

test('the first open shows the Setup page even when it opens on another page, like Settings', async () => {
  location.hash = '#/settings'
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Let’s get you set up.' })).toBeInTheDocument()
})

test('Go to Home works at once, while the models still download', async () => {
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Go to Home' }))
  expect(await screen.findByRole('heading', { name: 'What are we talking about tonight?' })).toBeInTheDocument()
})

test('an Episode pasted meanwhile says it is waiting for the models', async () => {
  setup = { ...setup, show: false }
  episodes = [{
    id: '1bR0gtecoHU', title: 'Databricks CEO', show: 'All-In Podcast', duration: 3726, status: 'waiting',
    step: 'transcript', progress: null, note: 'Waiting for models…', steps_done: ['audio'], error: null,
    can_cancel: true, warning: null, waiting_for_ai: null,
  }]
  render(<App />)
  expect(await screen.findByText(/Waiting for models…/)).toBeInTheDocument()
})

test('the Models row ticks green when done, and turns red with Retry when the download failed', async () => {
  render(<App />)
  await screen.findByRole('heading', { name: 'Let’s get you set up.' })
  act(() => FakeSource.emit('models', { ...downloading, state: 'failed', error: 'speakers: No internet' }))
  expect(within(row('Models')).getByText(/didn’t download/)).toBeInTheDocument()
  fireEvent.click(within(row('Models')).getByRole('button', { name: 'Retry' }))
  await vi.waitFor(() => expect(posted).toContain('/api/models/retry'))

  act(() => FakeSource.emit('models', { ...downloading, state: 'ready', percent: 100 }))
  expect(within(row('Models')).getByText('Done')).toBeInTheDocument()
})

test('the AI row finds Claude signed out: Sign in, or use an API key instead', async () => {
  render(<App />)
  const ai = await screen.findByRole('listitem', { name: 'AI' })
  expect(await within(ai).findByText(/Found Claude on this Mac/)).toBeInTheDocument()
  fireEvent.click(within(ai).getByRole('button', { name: 'Sign in' }))
  await vi.waitFor(() => expect(posted).toContain('/api/claude/sign-in'))

  fireEvent.click(screen.getByRole('link', { name: 'Use an API key instead' }))
  expect(location.hash).toBe('#/settings')
})

test('with Claude signed out and Codex signed in, the AI row shows the signed-in one', async () => {
  signedIn = false
  setup = { ...setup, ais: [{ id: 'claude', name: 'Claude', installed: true }, { id: 'codex', name: 'Codex', installed: true }] }
  const fetch = globalThis.fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) =>
    url === '/api/codex/sign-in'
      ? new Response(JSON.stringify({ signed_in: true, installed: true }), { headers: { 'content-type': 'application/json' } })
      : fetch(url, init),
  )
  render(<App />)
  const ai = await screen.findByRole('listitem', { name: 'AI' })
  expect(await within(ai).findByText('Codex is signed in. Summaries and Chat are ready.')).toBeInTheDocument()
})

test('with no AI on this Mac: the official install command, Copy, and Check again', async () => {
  setup = { ...setup, ais: [{ id: 'claude', name: 'Claude', installed: false }, { id: 'codex', name: 'Codex', installed: false }] }
  const copied: string[] = []
  vi.stubGlobal('navigator', { clipboard: { writeText: async (text: string) => void copied.push(text) } })
  render(<App />)
  const ai = await screen.findByRole('listitem', { name: 'AI' })
  expect(await within(ai).findByText('curl -fsSL https://claude.ai/install.sh | bash')).toBeInTheDocument()
  fireEvent.click(within(ai).getByRole('button', { name: 'Copy' }))
  await vi.waitFor(() => expect(copied).toEqual(['curl -fsSL https://claude.ai/install.sh | bash']))

  setup = { ...setup, ais: [{ id: 'claude', name: 'Claude', installed: true }, { id: 'codex', name: 'Codex', installed: false }] }
  signedIn = true
  fireEvent.click(within(ai).getByRole('button', { name: 'Check again' }))
  expect(await within(ai).findByText('Done')).toBeInTheDocument()
})

test('a failed model download shows a banner on every page, with Retry', async () => {
  setup = { ...setup, show: false }
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (init?.method === 'POST') posted.push(url)
    const body = url === '/api/problems'
      ? { problems: [{ id: 'models', message: 'Pod_Convo couldn’t download its models.', advice: 'Check your internet, then Retry.', button: 'Retry', details: 'x' }] }
      : url === '/api/episodes' ? { episodes: [] } : {}
    return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
  })
  render(<App />)
  const banner = await screen.findByRole('alert')
  fireEvent.click(within(banner).getByRole('button', { name: 'Retry' }))
  await vi.waitFor(() => expect(posted).toContain('/api/problems/models/fix'))
})
