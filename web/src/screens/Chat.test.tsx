import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import type { Chat, Episode } from '../lib/api'
import { FakePlayer, FakeSource, FakeYT } from '../test-fakes'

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
  steps_done: ['audio', 'transcript', 'speakers'],
  error: null,
  can_cancel: false,
  warning: null,
}
const transcript = {
  done: true,
  speakers: [{ id: 'S1', name: 'Paul', role: null, confirmed: false }],
  lines: [{ speaker: 'S1', start: 0, end: 40, text: 'Nobody has to break a rule.' }],
}
const saved: Chat = {
  id: 'c1',
  name: 'Who is the guest?',
  ai: 'claude',
  started: '2026-12-11T10:00:00-05:00',
  messages: [
    { role: 'user', text: 'Who is the guest?', at: '' },
    { role: 'ai', text: 'Paul Christiano [00:18:40].\n\nHe worries about a slow handover [01:02:03–01:04:00].', at: '' },
  ],
  answering: false,
  draft: null,
  queued: [],
}
let chats: Chat[]
let posted: { url: string; body: unknown }[]

beforeEach(() => {
  chats = []
  posted = []
  FakePlayer.made = []
  vi.stubGlobal('YT', FakeYT)
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const reply = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
    if (init?.method === 'POST') {
      const body = JSON.parse(String(init.body ?? '{}'))
      posted.push({ url, body })
      if (url === `/api/episodes/${episode.id}/chats`) {
        const chat: Chat = {
          ...saved,
          id: 'new',
          name: body.text,
          messages: [{ role: 'user', text: body.text, at: '' }],
          answering: true,
        }
        return reply({ chat }, 201)
      }
      return reply({}, 200)
    }
    if (url === '/api/problems') return reply({ problems: [] })
    if (url === `/api/episodes/${episode.id}`) return reply({ episode, youtube: null })
    if (url === `/api/episodes/${episode.id}/transcript`) return reply(transcript)
    if (url === `/api/episodes/${episode.id}/chats`) return reply({ chats })
    return new Response('{}', { status: 404 })
  })
  location.hash = `#/episode/${episode.id}`
})

afterEach(() => vi.unstubAllGlobals())

test('a saved Chat shows again: the question in a bubble, the answer with ▶ times, and the AI in the header', async () => {
  chats = [saved]
  render(<App />)

  const chat = await screen.findByRole('region', { name: 'Chat' })
  expect(await screen.findByText('Who is the guest?', { selector: '[data-role=user]' })).toBeInTheDocument()
  expect(chat).toHaveTextContent('· Claude')
  expect(chat).toHaveTextContent('He worries about a slow handover')
  fireEvent.click(screen.getByRole('button', { name: 'Play from 18:40' }))
  fireEvent.click(screen.getByRole('button', { name: 'Play from 1:02:03' })) // a range plays from its start
  expect(FakePlayer.made.at(-1)!.seeks).toEqual([1120, 3723])
})

test('asking: the question is sent, the answer streams in under a quiet status line, then it is saved', async () => {
  render(<App />)
  expect(await screen.findByText('Ask anything about this Episode.')).toBeInTheDocument()

  const box = screen.getByRole('textbox', { name: 'Ask about this Episode' })
  fireEvent.change(box, { target: { value: 'What is his main worry?' } })
  fireEvent.keyDown(box, { key: 'Enter' })

  expect(await screen.findByText('What is his main worry?', { selector: '[data-role=user]' })).toBeInTheDocument()
  expect(posted).toEqual([{ url: `/api/episodes/${episode.id}/chats`, body: { text: 'What is his main worry?' } }])
  expect(box).toHaveValue('')

  const draft = { episode: episode.id, chat: 'new' }
  await act(async () => FakeSource.emit('chat_draft', { ...draft, status: 'Reading the Transcript…', text: '' }))
  expect(screen.getByText('Reading the Transcript…')).toBeInTheDocument()
  await act(async () => FakeSource.emit('chat_draft', { ...draft, status: 'Writing…', text: 'A slow handover' }))
  expect(screen.getByText('A slow handover')).toBeInTheDocument()

  const done: Chat = {
    ...saved,
    id: 'new',
    name: 'What is his main worry?',
    messages: [
      { role: 'user', text: 'What is his main worry?', at: '' },
      { role: 'ai', text: 'A slow handover to AIs.', at: '' },
    ],
  }
  await act(async () => FakeSource.emit('chat', { episode: episode.id, chat: done }))
  expect(screen.getByText('A slow handover to AIs.')).toBeInTheDocument()
  expect(screen.queryByText('Writing…')).not.toBeInTheDocument()

  fireEvent.change(box, { target: { value: 'And then?' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  expect(posted.at(-1)).toEqual({ url: `/api/episodes/${episode.id}/chats/new/messages`, body: { text: 'And then?' } })
})

test('a follow-up asked while Claude is answering shows as waiting its turn, after the answer being written', async () => {
  chats = [{ ...saved, answering: true, draft: { status: 'Writing…', text: 'Paul' }, queued: ['And then?'] }]
  render(<App />)

  const waiting = await screen.findByText('And then?', { selector: '[data-role=user]' })
  expect(screen.getByText('Paul').compareDocumentPosition(waiting)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  expect(screen.getByText('Waiting its turn')).toBeInTheDocument()
})

test('an answer that broke shows inline, with its details', async () => {
  chats = [
    {
      ...saved,
      messages: [
        saved.messages[0],
        { role: 'ai', text: '', at: '', error: { message: "Claude couldn't answer.", advice: 'Ask again in a moment.', details: 'Not logged in' } },
      ],
    },
  ]
  render(<App />)

  expect(await screen.findByText("Claude couldn't answer.")).toBeInTheDocument()
  expect(screen.getByText('Ask again in a moment.')).toBeInTheDocument()
})
