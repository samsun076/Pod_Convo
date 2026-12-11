import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, onTestFinished, test, vi } from 'vitest'
import { App } from '../App'
import type { Chat, Episode, KeptAnswer } from '../lib/api'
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
  waiting_for_ai: null,
  can_cancel: false,
  warning: null,
}
const transcript = {
  done: true,
  speakers: [{ id: 'S1', name: 'Paul', role: null, confirmed: false }],
  lines: [
    { speaker: 'S1', start: 0, end: 40, text: 'Welcome back.' },
    { speaker: 'S1', start: 1120.4, end: 1130, text: 'Nobody has to break a rule for that to happen.' },
  ],
}
const nobody = { time: 1120.4, speaker: 'Paul', quote: 'Nobody has to break a rule.' }
const saved: Chat = {
  id: 'c1',
  name: 'Who is the guest?',
  ai: 'claude',
  started: '2026-12-11T10:00:00-05:00',
  messages: [
    { role: 'user', text: 'Who is the guest?', at: '' },
    {
      role: 'ai',
      text: 'Paul Christiano [00:18:40].\n\nHe worries about a slow handover [01:02:03–01:04:00].',
      at: '',
      links: [nobody],
      moments: [nobody, { time: 3723, speaker: 'Dwarkesh', quote: 'So what happens next?' }],
    },
  ],
  answering: false,
  draft: null,
  queued: [],
}
let chats: Chat[]
let kept: KeptAnswer[]
let posted: { url: string; body: unknown }[]
let deleted: string[]
let signedIn: boolean | null // null: no `claude` installed
let deleteFails: boolean
let codexSignedIn: boolean
let starters: string[] | null // the Summary's Starter questions; null: no Summary yet
let topics: { start: number; end: number; title: string; gist: string }[] // the Summary's Topic timeline

beforeEach(() => {
  chats = []
  kept = []
  posted = []
  deleted = []
  signedIn = true
  deleteFails = false
  codexSignedIn = true
  starters = null
  topics = []
  FakePlayer.made = []
  vi.stubGlobal('YT', FakeYT)
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const reply = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
    if (init?.method === 'PATCH') {
      const chat = { ...chats.find((c) => url.endsWith(`/chats/${c.id}`))!, name: JSON.parse(String(init.body)).name }
      chats = chats.map((c) => (c.id === chat.id ? chat : c))
      return reply({ chat })
    }
    if (init?.method === 'DELETE') {
      if (deleteFails) return reply({ detail: 'Trash failed' }, 500)
      deleted.push(url)
      chats = chats.filter((c) => !url.endsWith(`/chats/${c.id}`))
      kept = kept.filter((k) => !url.endsWith(`/${k.id}`))
      return reply({})
    }
    if (url.endsWith('/opened')) return reply({}) // the Hub notes it was opened
    if (init?.method === 'POST') {
      const body = JSON.parse(String(init.body ?? '{}'))
      posted.push({ url, body })
      if (url === `/api/episodes/${episode.id}/kept`) {
        const answer = saved.messages[body.message]
        const entry: KeptAnswer = {
          id: 'k1',
          question: 'Who is the guest?',
          answer: answer.text,
          links: answer.links ?? [],
          moments: answer.moments ?? [],
          chat: body.chat,
          chat_name: 'Who is the guest?',
          message: body.message,
          kept: '2026-12-04T10:00:00-05:00',
        }
        kept = [entry]
        return reply({ kept: entry }, 201)
      }
      if (url === `/api/episodes/${episode.id}/chats`) {
        const chat: Chat = {
          ...saved,
          id: 'new',
          name: body.text,
          messages: [{ role: 'user', text: body.text, at: '' }],
          answering: true,
          continued_from: body.continued_from
            ? { id: body.continued_from, name: chats.find((c) => c.id === body.continued_from)!.name }
            : null,
        }
        return reply({ chat }, 201)
      }
      return reply({}, 200)
    }
    if (url === '/api/problems') return reply({ problems: [] })
    if (url === '/api/ais') return reply({ ais: [{ id: 'claude', name: 'Claude (my login)' }], default: 'claude' })
    if (url === '/api/claude/sign-in')
      return reply({ signed_in: signedIn, installed: signedIn !== null, install_command: 'curl -fsSL https://claude.ai/install.sh | bash' })
    if (url === '/api/codex/sign-in') return reply({ signed_in: codexSignedIn })
    if (url === `/api/episodes/${episode.id}`) {
      const done = starters ? [...episode.steps_done, 'names', 'summary'] : episode.steps_done
      return reply({ episode: { ...episode, steps_done: done }, youtube: null })
    }
    if (url === `/api/episodes/${episode.id}/summary`) {
      const summary = { written: '2026-12-04T10:00:00+00:00', ai: 'claude', theme: 'A slow handover.', key_points: [],
        topics, guests: [], mentioned: [], quotes: [], starters }
      return reply({ summary: starters ? summary : null, older: [] })
    }
    if (url === `/api/episodes/${episode.id}/transcript`) return reply(transcript)
    if (url === `/api/episodes/${episode.id}/chats`) return reply({ chats })
    if (url === `/api/episodes/${episode.id}/kept`) return reply({ kept })
    return new Response('{}', { status: 404 })
  })
  location.hash = `#/episode/${episode.id}`
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('a saved Chat shows again: the question in a bubble, the answer with ▶ times, and the AI in the header', async () => {
  chats = [saved]
  render(<App />)

  const chat = await screen.findByRole('region', { name: 'Chat' })
  expect(await screen.findByText('Who is the guest?', { selector: '[data-role=user]' })).toBeInTheDocument()
  expect(chat).toHaveTextContent('· Claude')
  expect(chat).toHaveTextContent('He worries about a slow handover')
  fireEvent.click(screen.getByRole('button', { name: 'Play from 18:40' }))
  fireEvent.click(screen.getByRole('button', { name: 'Play from 1:02:03' })) // a range plays from its start
  expect(FakePlayer.made.at(-1)!.seeks).toEqual([1120.4, 3723]) // the cited line's start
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
  chats = [{ ...saved, answering: true, draft: { status: 'Writing…', text: 'Paul, who' }, queued: ['And then?'] }]
  render(<App />)

  const waiting = await screen.findByText('And then?', { selector: '[data-role=user]' })
  expect(screen.getByText('Paul, who').compareDocumentPosition(waiting)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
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

const broke = (error: { message: string; advice: string; details: string; kind?: string }): Chat => ({
  ...saved,
  messages: [saved.messages[0], { role: 'ai', text: '', at: '', error }],
})

test('an answer that says Claude is signed out offers Sign in, even when the sign-in check says all is well', async () => {
  // An expired login: the startup reply still has a token, but every answer is refused.
  chats = [broke({ message: "Claude isn't signed in.", advice: 'Sign in, then send again.', details: 'OAuth token has expired', kind: 'signed_out' })]
  render(<App />)

  const error = await screen.findByRole('status', { name: "Claude isn't signed in." })
  fireEvent.click(within(error).getByRole('button', { name: 'Sign in' }))
  expect(posted).toContainEqual({ url: '/api/claude/sign-in', body: {} })
})

test('a Transcript too big for the AI says so, with Open Settings', async () => {
  chats = [broke({ message: 'This Transcript is too big for Claude.', advice: 'Pick a model with more room in Settings › AI, or start a Chat with another AI.', details: 'Prompt is too long', kind: 'too_big' })]
  render(<App />)

  const error = await screen.findByRole('region', { name: 'This Transcript is too big for Claude.' })
  fireEvent.click(within(error).getByRole('button', { name: 'Open Settings' }))
  expect(location.hash).toBe('#/settings')
})

test('any other broken answer offers Retry, which asks its question again', async () => {
  chats = [broke({ message: "Claude couldn't answer.", advice: 'Ask again in a moment.', details: 'API Error: 529' })]
  render(<App />)

  const error = await screen.findByRole('region', { name: "Claude couldn't answer." })
  fireEvent.click(within(error).getByRole('button', { name: 'Retry' }))
  await act(async () => {})
  expect(posted.at(-1)).toEqual({ url: `/api/episodes/${episode.id}/chats/c1/messages`, body: { text: 'Who is the guest?' } })
})

test('with no `claude` installed, an empty Chat shows how to install it instead of Starter questions', async () => {
  signedIn = null
  render(<App />)

  expect(await screen.findByText("Pod_Convo couldn't find Claude.")).toBeInTheDocument()
  expect(screen.getByText('curl -fsSL https://claude.ai/install.sh | bash')).toBeInTheDocument()
  expect(screen.queryByRole('list', { name: 'Starter questions' })).not.toBeInTheDocument()
  signedIn = true // installed, in Terminal
  fireEvent.click(screen.getByRole('button', { name: 'Check again' }))
  expect(await screen.findByRole('list', { name: 'Starter questions' })).toBeInTheDocument()
})

test('a Chat that could not be deleted says so and stays', async () => {
  chats = [saved]
  deleteFails = true
  render(<App />)
  await screen.findByText(/He worries about a slow handover/)

  fireEvent.click(screen.getByRole('button', { name: 'Chat: Who is the guest?' }))
  fireEvent.click(screen.getByRole('menuitem', { name: 'Delete' }))
  fireEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Delete' }))

  expect(await screen.findByText("Pod_Convo couldn't delete this Chat.")).toBeInTheDocument()
  expect(screen.getByText(/He worries about a slow handover/)).toBeInTheDocument()
})

const chatPosts = () => posted.filter((p) => p.url.includes('/chats'))

test('signed out: Chat says so with Sign in, keeps what was typed, and says "Send again" once signed in', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  signedIn = false
  render(<App />)

  expect(await screen.findByText("Claude isn't signed in.")).toBeInTheDocument()
  const box = screen.getByRole('textbox', { name: 'Ask about this Episode' })
  fireEvent.change(box, { target: { value: 'Who is the guest?' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' })) // never disabled…
  await act(async () => {})
  expect(chatPosts()).toEqual([]) // …but nothing goes to a signed-out Claude
  expect(box).toHaveValue('Who is the guest?')

  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(posted).toContainEqual({ url: '/api/claude/sign-in', body: {} }) // opens Terminal running `claude auth login`

  signedIn = true // the user signed in, in Terminal
  await act(async () => vi.advanceTimersByTimeAsync(3000))
  expect(screen.getByText('Signed in. Send again.')).toBeInTheDocument()
  expect(screen.queryByText("Claude isn't signed in.")).not.toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  await act(async () => {})
  expect(chatPosts()).toEqual([{ url: `/api/episodes/${episode.id}/chats`, body: { text: 'Who is the guest?' } }])
})

test('a Codex Chat checks the sign-in of Codex, and Sign in opens Terminal running codex login', async () => {
  chats = [{ ...saved, ai: 'codex' }]
  codexSignedIn = false
  render(<App />)

  expect(await screen.findByText("Codex isn't signed in.")).toBeInTheDocument()
  expect(screen.getByText('· Codex')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(posted).toContainEqual({ url: '/api/codex/sign-in', body: {} })
})

test('sign-in is checked again when the window gets focus, and when an answer comes back signed out', async () => {
  chats = [saved]
  render(<App />)
  await screen.findByText('Who is the guest?', { selector: '[data-role=user]' })

  signedIn = false
  await act(async () => fireEvent.focus(window))
  expect(await screen.findByText("Claude isn't signed in.")).toBeInTheDocument()

  signedIn = true
  await act(async () => fireEvent.focus(window))
  expect(await screen.findByText('Signed in. Send again.')).toBeInTheDocument()

  signedIn = false // signed out somewhere else, mid-chat
  const refused = { role: 'ai' as const, text: '', at: '', error: { message: "Claude isn't signed in.", advice: 'Sign in, then send again.', details: 'Not logged in', kind: 'signed_out' } }
  const chat = { ...saved, messages: [...saved.messages, { role: 'user' as const, text: 'And then?', at: '' }, refused] }
  await act(async () => FakeSource.emit('chat', { episode: episode.id, chat }))
  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument()
  expect(screen.getAllByText("Claude isn't signed in.")).toHaveLength(1)
})

test('Stop uses the CLI\'s interrupt; if Claude is still going a few seconds later, Force stop shows', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  chats = [{ ...saved, answering: true, draft: { status: 'Writing…', text: 'Paul' } }]
  render(<App />)

  fireEvent.click(await screen.findByRole('button', { name: 'Stop' }))
  expect(posted.at(-1)).toEqual({ url: `/api/episodes/${episode.id}/chats/c1/stop`, body: {} })
  expect(screen.queryByRole('button', { name: 'Force stop' })).not.toBeInTheDocument()

  await act(async () => vi.advanceTimersByTimeAsync(3000))
  fireEvent.click(screen.getByRole('button', { name: 'Force stop' }))
  expect(posted.at(-1)).toEqual({ url: `/api/episodes/${episode.id}/chats/c1/stop`, body: { force: true } })
})

test('a ▶ chip shows the Speaker and the quote on hover; a click plays there and scrolls the open Transcript', async () => {
  chats = [saved]
  const scrolled: string[] = []
  const before = Element.prototype.scrollIntoView
  Element.prototype.scrollIntoView = function (this: Element) {
    scrolled.push(this.textContent ?? '')
  }
  onTestFinished(() => {
    Element.prototype.scrollIntoView = before
  })
  render(<App />)
  fireEvent.click(await screen.findByRole('tab', { name: 'Transcript' }))

  const chip = within(await screen.findByRole('region', { name: 'Chat' })).getByRole('button', { name: 'Play from 18:40' })
  fireEvent.mouseEnter(chip)
  expect(screen.getByRole('tooltip')).toHaveTextContent('Paul“Nobody has to break a rule.”')
  fireEvent.click(chip)

  expect(FakePlayer.made.at(-1)!.seeks).toEqual([1120.4])
  expect(screen.getByRole('tab', { name: 'Transcript' })).toHaveAttribute('aria-selected', 'true') // never switches
  expect(scrolled.at(-1)).toContain('Nobody has to break a rule for that to happen.')
})

test('under an answer: moment cards (Speaker, time, short quote) that play the moment', async () => {
  chats = [saved]
  render(<App />)

  const cards = within(await screen.findByRole('list', { name: 'Moments' })).getAllByRole('button')
  expect(cards).toHaveLength(2)
  expect(cards[0]).toHaveTextContent('Paul18:40“Nobody has to break a rule.”')
  fireEvent.click(cards[1])
  expect(FakePlayer.made.at(-1)!.seeks).toEqual([3723])
})

test('Keep keeps an answer: it shows as Kept, in the Kept tab with its count, and in the top bar; Keep again lets it go', async () => {
  chats = [saved]
  render(<App />)

  fireEvent.click(await screen.findByRole('button', { name: 'Keep' }))
  expect(posted).toContainEqual({ url: `/api/episodes/${episode.id}/kept`, body: { chat: 'c1', message: 1 } })
  expect(await screen.findByRole('button', { name: 'Kept', pressed: true })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Kept 1' })).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: 'Kept 1' })) // the top bar
  const pane = screen.getByRole('tabpanel', { name: 'Kept' })
  expect(pane).toHaveTextContent('Who is the guest?')
  expect(pane).toHaveTextContent('He worries about a slow handover')
  expect(pane).toHaveTextContent('from “Who is the guest?”')
  expect(within(pane).getByRole('button', { name: 'Play from 18:40' })).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: 'Kept', pressed: true }))
  expect(deleted).toEqual([`/api/episodes/${episode.id}/kept/k1`])
  expect(await screen.findByRole('tab', { name: 'Kept' })).toBeInTheDocument()
})

test('Copy copies the answer; Retry asks its question again', async () => {
  chats = [saved]
  const copied: string[] = []
  vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText: async (text: string) => void copied.push(text) } })
  render(<App />)

  fireEvent.click(await screen.findByRole('button', { name: 'Copy' }))
  expect(copied).toEqual([saved.messages[1].text])

  fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
  await act(async () => {})
  expect(posted.at(-1)).toEqual({ url: `/api/episodes/${episode.id}/chats/c1/messages`, body: { text: 'Who is the guest?' } })
})

test('an empty Chat offers the 3 Starter questions; clicking one asks it at once, and a running Chat has none', async () => {
  starters = ['Why would a takeover look boring?', 'What would change his odds?', 'What should labs do first?']
  render(<App />)

  const offered = await screen.findByRole('list', { name: 'Starter questions' })
  expect(within(offered).getAllByRole('button').map((b) => b.textContent)).toEqual(starters)
  fireEvent.click(within(offered).getByRole('button', { name: 'What would change his odds?' }))

  await act(async () => {})
  expect(chatPosts()).toEqual([{ url: `/api/episodes/${episode.id}/chats`, body: { text: 'What would change his odds?' } }])
  expect(screen.queryByRole('list', { name: 'Starter questions' })).not.toBeInTheDocument()
})

test('before the Summary exists, an empty Chat offers 3 plain questions', async () => {
  render(<App />)

  const offered = await screen.findByRole('list', { name: 'Starter questions' })
  expect(within(offered).getAllByRole('button').map((b) => b.textContent)).toEqual([
    "What's the main idea?",
    'What did the guest disagree with?',
    'Give me the best 5 minutes',
  ])
})

test('signed out, an empty Chat shows the sign-in box and no Starter questions', async () => {
  signedIn = false
  starters = ['Why would a takeover look boring?', 'What would change his odds?', 'What should labs do first?']
  render(<App />)

  expect(await screen.findByText("Claude isn't signed in.")).toBeInTheDocument()
  expect(screen.queryByRole('list', { name: 'Starter questions' })).not.toBeInTheDocument()
})

test('**bold** in an answer shows as bold, not as stars', async () => {
  chats = [{ ...saved, messages: [saved.messages[0], { role: 'ai', text: 'He is **Paul Christiano** [00:18:40].', at: '' }] }]
  render(<App />)

  const bold = await screen.findByText('Paul Christiano')
  expect(bold.tagName).toBe('STRONG')
  expect(screen.getByRole('region', { name: 'Chat' })).not.toHaveTextContent('**')
  expect(screen.getByRole('button', { name: 'Play from 18:40' })).toBeInTheDocument()
})

// ── many Chats per Episode (ticket 15) ──

const second: Chat = { ...saved, id: 'c2', name: 'Odds he gives', started: '2026-12-11T11:00:00-05:00',
  messages: [{ role: 'user', text: 'Odds he gives', at: '' }, { role: 'ai', text: 'About 20%.', at: '' }] }

const header = () => screen.getByRole('button', { name: /^Chat: / })

test('the Chat name in the header is a menu of every Chat, newest first, plus New Chat; picking one switches', async () => {
  chats = [{ ...second, recap: 'Why he avoids a single number.' }, saved]
  render(<App />)

  expect(await screen.findByText('About 20%.')).toBeInTheDocument() // the newest Chat opens
  fireEvent.click(header())
  const menu = screen.getByRole('menu', { name: 'Chats' })
  const items = within(menu).getAllByRole('menuitem')
  expect(items.map((item) => item.textContent)).toEqual([
    'Odds he gives', // its Recap shows on hover
    'Who is the guest?',
    'New Chat' + 'Uses Claude (my login)',
    'Rename',
    'Delete',
  ])

  fireEvent.click(items[1])
  expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  expect(await screen.findByText(/He worries about a slow handover/)).toBeInTheDocument()
  expect(screen.queryByText('About 20%.')).not.toBeInTheDocument()
  expect(header()).toHaveTextContent('Who is the guest?')

  fireEvent.click(header())
  fireEvent.click(screen.getByRole('menuitem', { name: /New Chat/ }))
  expect(screen.getByText('Ask anything about this Episode.')).toBeInTheDocument()
  expect(header()).toHaveTextContent('New Chat')
  const box = screen.getByRole('textbox', { name: 'Ask about this Episode' })
  fireEvent.change(box, { target: { value: 'A third one?' } })
  fireEvent.keyDown(box, { key: 'Enter' })
  await screen.findByText('A third one?', { selector: '[data-role=user]' })
  expect(posted.at(-1)).toEqual({ url: `/api/episodes/${episode.id}/chats`, body: { text: 'A third one?' } })
})

test('Rename gives this Chat a new name; Delete asks first, then the next newest Chat shows', async () => {
  chats = [second, saved]
  render(<App />)
  await screen.findByText('About 20%.')

  fireEvent.click(header())
  fireEvent.click(screen.getByRole('menuitem', { name: 'Rename' }))
  const name = screen.getByRole('textbox', { name: 'Chat name' })
  fireEvent.change(name, { target: { value: 'His odds' } })
  fireEvent.keyDown(name, { key: 'Enter' })
  expect(await screen.findByRole('button', { name: 'Chat: His odds' })).toBeInTheDocument()

  fireEvent.click(header())
  fireEvent.click(screen.getByRole('menuitem', { name: 'Delete' }))
  const sure = screen.getByRole('alertdialog', { name: 'Delete this Chat?' })
  expect(sure).toHaveTextContent('Delete “His odds”?')
  fireEvent.click(within(sure).getByRole('button', { name: 'Cancel' }))
  expect(deleted).toEqual([])
  expect(screen.getByText('About 20%.')).toBeInTheDocument()

  fireEvent.click(header())
  fireEvent.click(screen.getByRole('menuitem', { name: 'Delete' }))
  fireEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Delete' }))
  expect(await screen.findByText(/He worries about a slow handover/)).toBeInTheDocument()
  expect(deleted).toEqual([`/api/episodes/${episode.id}/chats/c2`])
  fireEvent.click(header())
  expect(screen.getAllByRole('menuitem').map((item) => item.textContent)).toContain('Who is the guest?')
  expect(screen.getAllByRole('menuitem').map((item) => item.textContent)).not.toContain('His odds')
})

test('Ask about this on a Topic starts a new Chat named after it, with the cursor in the Ask box; nothing is sent', async () => {
  chats = [saved]
  starters = ['Why would it look boring?']
  topics = [{ start: 221, end: 965, title: 'What “takeover” actually means', gist: 'Not robots.' }]
  render(<App />)
  await screen.findByText(/He worries about a slow handover/)

  fireEvent.click(await screen.findByRole('button', { name: 'Ask about this' }))

  expect(header()).toHaveTextContent('What “takeover” actually means')
  expect(screen.getByRole('region', { name: 'Chat' })).toHaveTextContent('“What “takeover” actually means”, 3:41–16:05.')
  const box = screen.getByRole('textbox', { name: 'Ask about this Episode' })
  expect(box).toHaveFocus()
  const asked = () => posted.filter((p) => !p.url.endsWith('/leave')) // leaving a Chat only asks for its Recap
  expect(asked()).toEqual([])

  fireEvent.change(box, { target: { value: 'Explain it simply?' } })
  fireEvent.keyDown(box, { key: 'Enter' })
  await screen.findByText('Explain it simply?', { selector: '[data-role=user]' })
  expect(asked()).toEqual([
    {
      url: `/api/episodes/${episode.id}/chats`,
      body: { text: 'Explain it simply?', topic: { title: 'What “takeover” actually means', start: 221, end: 965 } },
    },
  ])
})

// ── Recaps, the context ring and Start fresh Chat (ticket 16) ──

const ring = () => screen.getByRole('img', { name: /^Context / })
const full = (used: number, start = 30000) => ({ used, size: 100000, start, fresh_at: 0.8 })

test('the context ring says how full the Chat is, turns red at 90%, and offers Start fresh Chat from 80%', async () => {
  chats = [{ ...second, context: full(18000) }]
  const { unmount } = render(<App />)

  expect(await screen.findByText('About 20%.')).toBeInTheDocument()
  expect(ring()).toHaveAccessibleName('Context 18,000 of 100,000 tokens, 18% used')
  expect(ring()).not.toHaveAttribute('data-full')
  expect(screen.queryByRole('button', { name: 'Start fresh Chat' })).not.toBeInTheDocument()
  unmount()

  chats = [{ ...second, context: full(85000) }]
  const again = render(<App />)
  await screen.findByText('About 20%.')
  expect(ring()).toHaveAccessibleName('Context 85,000 of 100,000 tokens, 85% used')
  expect(ring()).not.toHaveAttribute('data-full')
  expect(screen.getByRole('button', { name: 'Start fresh Chat' })).toBeInTheDocument()
  again.unmount()

  chats = [{ ...second, context: full(91000) }]
  render(<App />)
  await screen.findByText('About 20%.')
  expect(ring()).toHaveAttribute('data-full')
})

test('Start fresh Chat opens a new Chat continued from the old one, with a link back; the old one stays', async () => {
  chats = [{ ...second, context: full(85000) }, saved]
  render(<App />)
  await screen.findByText('About 20%.')

  fireEvent.click(screen.getByRole('button', { name: 'Start fresh Chat' }))

  const chat = screen.getByRole('region', { name: 'Chat' })
  expect(chat).toHaveTextContent('Continued from “Odds he gives”')
  expect(posted).toContainEqual({ url: `/api/episodes/${episode.id}/chats/c2/leave`, body: {} }) // its Recap is due
  const box = screen.getByRole('textbox', { name: 'Ask about this Episode' })
  fireEvent.change(box, { target: { value: 'Go on?' } })
  fireEvent.keyDown(box, { key: 'Enter' })
  await screen.findByText('Go on?', { selector: '[data-role=user]' })
  expect(posted.at(-1)).toEqual({ url: `/api/episodes/${episode.id}/chats`, body: { text: 'Go on?', continued_from: 'c2' } })

  fireEvent.click(screen.getByRole('button', { name: 'Odds he gives' })) // the link back
  expect(await screen.findByText('About 20%.')).toBeInTheDocument()
})

test("a Chat's Recap shows when its name is hovered in the menu", async () => {
  chats = [{ ...second, recap: 'Why he avoids a single number.' }, saved]
  render(<App />)
  await screen.findByText('About 20%.')

  fireEvent.click(header())
  const item = screen.getByRole('menuitem', { name: /Odds he gives/ })
  expect(screen.queryByText('Why he avoids a single number.')).not.toBeInTheDocument()

  fireEvent.mouseEnter(item)
  expect(screen.getByRole('tooltip')).toHaveTextContent('Why he avoids a single number.')
  fireEvent.mouseLeave(item)
  expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
})

test('a compacted Chat says so, and a Transcript that nearly fills the AI shows a warning', async () => {
  chats = [{ ...second, context: full(80000, 75000),
    messages: [second.messages[0], { ...second.messages[1], compacted: true }] }]
  render(<App />)
  await screen.findByText('About 20%.')

  expect(screen.getByText('Context compacted')).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Chat' })).toHaveTextContent(
    "This Transcript alone fills 75% of Claude's room",
  )
})

test('a Chat continued from one that was deleted names it with no link back', async () => {
  chats = [{ ...saved, continued_from: { id: 'gone1', name: 'Odds he gives', gone: true } }]
  render(<App />)

  const chat = await screen.findByRole('region', { name: 'Chat' })
  await vi.waitFor(() => expect(chat).toHaveTextContent('Continued from “Odds he gives” (deleted)'))
  expect(screen.queryByRole('button', { name: 'Odds he gives' })).not.toBeInTheDocument()
})
