import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import type { Problem } from '../lib/api'
import { FakeSource } from '../test-fakes'

/** Errors (spec §12): app-wide problems show as a slim banner on every page, each with one button. */
let problems: Problem[]
let posted: string[]
let signedIn: boolean

beforeEach(() => {
  problems = []
  posted = []
  signedIn = false
  vi.stubGlobal('EventSource', FakeSource)
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const reply = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
    if (init?.method === 'POST') {
      posted.push(url)
      if (url === '/api/problems/disk_full/fix') {
        problems = []
        return reply({ problems })
      }
      return reply({})
    }
    if (url === '/api/problems') return reply({ problems })
    if (url === '/api/claude/sign-in') return reply({ signed_in: signedIn, installed: true })
    if (url === '/api/episodes') return reply({ episodes: [] })
    if (url === '/api/setup') return reply({ show: false })
    return new Response('{}', { status: 404 })
  })
  location.hash = ''
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const full: Problem = {
  id: 'disk_full',
  message: 'Your Mac is almost full.',
  advice: 'Free up 2 GB and Pod_Convo carries on by itself.',
  button: 'Check again',
  details: '1.2 GB free on the disk that holds /Users/me/Pod_Convo.',
}

test('a nearly full Mac shows a banner with Check again and folded details with Copy', async () => {
  problems = [full]
  const copied: string[] = []
  vi.stubGlobal('navigator', { clipboard: { writeText: async (text: string) => void copied.push(text) } })
  render(<App />)

  const banner = await screen.findByRole('alert')
  expect(banner).toHaveTextContent('Your Mac is almost full. Free up 2 GB and Pod_Convo carries on by itself.')
  fireEvent.click(within(banner).getByText('Show details'))
  fireEvent.click(within(banner).getByRole('button', { name: 'Copy' }))
  expect(copied).toEqual([full.details])

  fireEvent.click(within(banner).getByRole('button', { name: 'Check again' }))
  await act(async () => {})
  expect(posted).toContain('/api/problems/disk_full/fix')
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('the banner comes and goes as the server says', async () => {
  render(<App />)
  await act(async () => {})
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()

  await act(async () => FakeSource.emit('problems', { problems: [full] }))
  expect(screen.getByRole('alert')).toHaveTextContent('Your Mac is almost full.')
  await act(async () => FakeSource.emit('problems', { problems: [] }))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('a signed-out AI shows a banner whose Sign in opens Terminal for that AI', async () => {
  problems = [
    {
      id: 'ai_signed_out',
      ai: 'claude',
      message: 'Claude is signed out.',
      advice: 'Summaries wait until you sign in, then carry on by themselves.',
      button: 'Sign in',
      details: 'Not logged in · Please run /login',
    },
  ]
  render(<App />)

  const banner = await screen.findByRole('alert')
  fireEvent.click(within(banner).getByRole('button', { name: 'Sign in' }))
  expect(posted).toContain('/api/claude/sign-in')
})

test('with no AI set up, the banner opens Settings', async () => {
  problems = [
    {
      id: 'no_ai',
      ai: null,
      message: 'No AI is set up.',
      advice: 'Summaries wait until you set one up, then carry on by themselves.',
      button: 'Open Settings',
      details: '',
    },
  ]
  render(<App />)

  fireEvent.click(within(await screen.findByRole('alert')).getByRole('button', { name: 'Open Settings' }))
  expect(location.hash).toBe('#/settings')
})

test('the models and yt-dlp banners use their own button', async () => {
  problems = [
    { id: 'models', message: "Pod_Convo couldn't download its models.", advice: 'Check your internet, then Retry.',
      button: 'Retry', details: 'fast: No internet' },
    { id: 'ytdlp_update', message: "Pod_Convo couldn't update its YouTube downloader.",
      advice: 'It tries again by itself.', button: 'Try again', details: 'Failed to fetch' },
  ]
  render(<App />)

  const [models, ytdlp] = await screen.findAllByRole('alert')
  fireEvent.click(within(models).getByRole('button', { name: 'Retry' }))
  fireEvent.click(within(ytdlp).getByRole('button', { name: 'Try again' }))
  expect(posted).toEqual(['/api/problems/models/fix', '/api/problems/ytdlp_update/fix'])
})
