import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import type { Episode } from '../lib/api'
import type { Speaker, Transcript } from '../lib/transcript'
import { FakeSource, FakeYT } from '../test-fakes'

/** Speaker names (spec §6.5): the AI's guess shows at once, with Looks right / Edit. */
const episode: Episode = {
  id: 'SyHM5hNPAEo',
  title: 'AIs might overthrow the government within a year',
  show: 'Dwarkesh Patel',
  duration: 5926,
  status: 'ready',
  step: null,
  progress: null,
  note: null,
  steps_done: ['audio', 'transcript', 'speakers', 'names'],
  error: null,
  waiting_for_ai: null,
  can_cancel: false,
  warning: null,
}
const guessed: Speaker[] = [
  { id: 'S1', name: 'Dwarkesh', role: 'host', confirmed: false },
  { id: 'S2', name: 'Paul Christiano', role: 'guest', confirmed: false },
]
const lines = [
  { speaker: 'S1', start: 0, end: 40, text: 'So walk me through it.' },
  { speaker: 'S2', start: 41, end: 80, text: 'Honestly, I think it looks pretty boring.' },
]
let transcript: Transcript
let sent: unknown[]
let failing: boolean

beforeEach(() => {
  transcript = { done: true, speakers: guessed, lines }
  sent = []
  failing = false
  vi.stubGlobal('YT', FakeYT)
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const reply = (body: unknown) =>
      new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } })
    if (url === '/api/problems') return reply({ problems: [] })
    if (url === `/api/episodes/${episode.id}`) return reply({ episode, youtube: null })
    if (url === `/api/episodes/${episode.id}/transcript`) return reply(transcript)
    if (url === `/api/episodes/${episode.id}/speakers` && init?.method === 'POST') {
      if (failing) return new Response('{}', { status: 409 })
      const { names } = JSON.parse(String(init.body)) as { names: Record<string, string> }
      sent.push(names)
      const speakers = transcript.speakers.map((s) => ({ ...s, name: names[s.id] ?? s.name, confirmed: true }))
      transcript = { ...transcript, speakers }
      return reply({ speakers })
    }
    return new Response('{}', { status: 404 })
  })
  location.hash = `#/episode/${episode.id}`
})

afterEach(() => vi.unstubAllGlobals())

async function openTranscript() {
  render(<App />)
  fireEvent.click(await screen.findByRole('tab', { name: 'Transcript' }))
}

test('the guessed names show at once with a bar; Looks right confirms them and the bar goes', async () => {
  await openTranscript()

  const bar = await screen.findByRole('status', { name: 'Speaker names' })
  expect(bar).toHaveTextContent('Speaker names guessed by AI: Dwarkesh (host) · Paul Christiano (guest)')
  expect(screen.getAllByRole('article')[1]).toHaveTextContent('Paul Christiano')

  fireEvent.click(within(bar).getByRole('button', { name: 'Looks right' }))

  expect(await screen.findByRole('tab', { name: 'Transcript' })).toBeInTheDocument()
  await vi.waitFor(() => expect(screen.queryByRole('status', { name: 'Speaker names' })).toBeNull())
  expect(sent).toEqual([{}])
})

test('Edit renames a Speaker and the Transcript shows the new name', async () => {
  await openTranscript()
  const bar = await screen.findByRole('status', { name: 'Speaker names' })
  fireEvent.click(within(bar).getByRole('button', { name: 'Edit' }))

  const form = screen.getByRole('form', { name: 'Edit Speaker names' })
  fireEvent.change(within(form).getByRole('textbox', { name: 'Speaker 2' }), { target: { value: 'Paul' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

  await vi.waitFor(() => expect(screen.getAllByRole('article')[1]).not.toHaveTextContent('Christiano'))
  expect(screen.getAllByRole('article')[1]).toHaveTextContent('Paul')
  expect(sent).toEqual([{ S2: 'Paul' }]) // only what the user changed, so a guess landing meanwhile is kept
})

test('with no AI the names stay Speaker 1, 2 with no bar, and Edit still names them', async () => {
  transcript = { done: true, speakers: guessed.map((s) => ({ ...s, name: null, role: null })), lines }
  await openTranscript()

  expect((await screen.findAllByRole('article'))[0]).toHaveTextContent('Speaker 1')
  expect(screen.queryByRole('status', { name: 'Speaker names' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Edit Speaker names' }))
  expect(screen.getByRole('form', { name: 'Edit Speaker names' })).toBeInTheDocument()
})

test('a rename made elsewhere arrives live', async () => {
  await openTranscript()
  await screen.findByRole('status', { name: 'Speaker names' })

  transcript = { ...transcript, speakers: [{ ...guessed[0], name: 'Dwarkesh Patel', confirmed: true }, guessed[1]] }
  await act(async () => FakeSource.emit('speakers', { episode: episode.id, speakers: transcript.speakers }))

  await vi.waitFor(() => expect(screen.getAllByRole('article')[0]).toHaveTextContent('Dwarkesh Patel'))
})

test('a failed Save keeps the form open with an error; a failed Looks right says so too', async () => {
  failing = true
  await openTranscript()
  const bar = await screen.findByRole('status', { name: 'Speaker names' })

  fireEvent.click(within(bar).getByRole('button', { name: 'Looks right' }))
  expect(await within(bar).findByText("Pod_Convo couldn't save the names. Try again.")).toBeInTheDocument()

  fireEvent.click(within(bar).getByRole('button', { name: 'Edit' }))
  const form = screen.getByRole('form', { name: 'Edit Speaker names' })
  fireEvent.change(within(form).getByRole('textbox', { name: 'Speaker 2' }), { target: { value: 'Paul' } })
  fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

  expect(await within(form).findByText("Pod_Convo couldn't save the names. Try again.")).toBeInTheDocument()
  expect(within(form).getByRole('textbox', { name: 'Speaker 2' })).toHaveValue('Paul')
})
