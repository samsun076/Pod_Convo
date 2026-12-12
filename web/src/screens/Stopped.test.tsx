import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import { FakeSource } from '../test-fakes'

/** The server (the network edge): up answers every request, down refuses the connection. */
let up: boolean
const reload = vi.fn()

beforeEach(() => {
  up = true
  reload.mockClear()
  vi.useFakeTimers()
  vi.stubGlobal('fetch', async (url: string) => {
    if (!up) throw new TypeError('Failed to fetch')
    const body = url === '/api/episodes' ? { episodes: [] } : url === '/api/problems' ? { problems: [] } : {}
    return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
  })
  vi.stubGlobal('location', Object.assign(new URL(window.location.href), { reload }))
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

function streamDrops() {
  for (const source of FakeSource.made) source.dispatchEvent(new Event('error'))
}

test('server gone while a window is open: the Stopped page, which reconnects by itself', async () => {
  render(<App />)
  up = false
  await act(async () => streamDrops())

  expect(screen.getByRole('heading', { name: 'Pod_Convo stopped.' })).toBeInTheDocument()
  expect(screen.getByText(/Open it again from the Pod_Convo launcher/)).toBeInTheDocument()
  expect(screen.getByText('This page reconnects by itself if it comes back.')).toBeInTheDocument()

  await act(async () => vi.advanceTimersByTime(3000))
  expect(reload).not.toHaveBeenCalled()

  up = true
  await act(async () => vi.advanceTimersByTime(1000))
  expect(reload).toHaveBeenCalledTimes(1)
})

test('a dropped stream with the server still up is not the Stopped page', async () => {
  render(<App />)
  await act(async () => streamDrops())
  await act(async () => vi.advanceTimersByTime(1000))
  expect(screen.queryByRole('heading', { name: 'Pod_Convo stopped.' })).not.toBeInTheDocument()
})

test('the Stopped page reloads as soon as the live stream is back', async () => {
  render(<App />)
  up = false
  await act(async () => streamDrops())
  expect(screen.getByRole('heading', { name: 'Pod_Convo stopped.' })).toBeInTheDocument()

  act(() => FakeSource.emit('hello', {}))
  expect(reload).toHaveBeenCalledTimes(1)
})
