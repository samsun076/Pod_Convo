import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'

/** Stands in for the server's /api/episodes (the network edge). */
type Answer = { status: number; body: unknown }
let library: unknown[]
let answers: Record<string, Answer>
let posted: unknown[]

const episode = {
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

beforeEach(() => {
  library = []
  posted = []
  answers = {}
  location.hash = ''
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const reply = (status: number, body: unknown) =>
      new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
    if (init?.method === 'POST') {
      const body = JSON.parse(String(init.body))
      posted.push(body)
      const answer = answers[body.link] ?? { status: 201, body: { episode } }
      if (answer.status === 201) library.unshift((answer.body as { episode: unknown }).episode)
      return reply(answer.status, answer.body)
    }
    if (url === '/api/episodes') return reply(200, { episodes: library })
    const one = library.find((e) => url === `/api/episodes/${(e as { id: string }).id}`)
    return one ? reply(200, { episode: one }) : reply(404, {})
  })
})

afterEach(() => vi.unstubAllGlobals())

function pasteInto(target: Element, text: string) {
  fireEvent.paste(target, { clipboardData: { getData: () => text } })
}

test('Home shows the heading over the paste box', () => {
  render(<App />)
  expect(
    screen.getByRole('heading', { name: 'What are we talking about tonight?' }),
  ).toBeInTheDocument()
  expect(screen.getByPlaceholderText('Paste a YouTube podcast link')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Add' })).toBeInTheDocument()
})

test('pasting a link in the box adds it: a toast and a card that is In line', async () => {
  render(<App />)
  pasteInto(screen.getByLabelText('YouTube link'), 'https://www.youtube.com/watch?v=1bR0gtecoHU')

  expect(await screen.findByText('Added.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Open it' })).toBeInTheDocument()
  const card = await screen.findByRole('article', { name: 'Databricks CEO: AGI Is Already Here' })
  expect(card).toHaveTextContent('All-In Podcast')
  expect(card).toHaveTextContent('1 h 02 m')
  expect(card).toHaveTextContent('In line')
  expect(posted).toEqual([{ link: 'https://www.youtube.com/watch?v=1bR0gtecoHU', long_ok: false }])
})

test('⌘V anywhere on Home adds the link on the clipboard', async () => {
  render(<App />)
  pasteInto(document.body, 'https://youtu.be/1bR0gtecoHU')
  expect(await screen.findByText('Added.')).toBeInTheDocument()
  expect(posted).toEqual([{ link: 'https://youtu.be/1bR0gtecoHU', long_ok: false }])
})

test('typing a link and pressing Add adds it', async () => {
  render(<App />)
  fireEvent.change(screen.getByLabelText('YouTube link'), { target: { value: 'https://youtu.be/1bR0gtecoHU' } })
  fireEvent.click(screen.getByRole('button', { name: 'Add' }))
  expect(await screen.findByText('Added.')).toBeInTheDocument()
})

test('a refused link shows one red line and no card', async () => {
  answers['https://example.com'] = {
    status: 422,
    body: { refused: "That isn't a YouTube link. Paste a link to one YouTube video." },
  }
  render(<App />)
  pasteInto(document.body, 'https://example.com')
  expect(await screen.findByRole('alert')).toHaveTextContent(
    "That isn't a YouTube link. Paste a link to one YouTube video. Nothing was added.",
  )
  expect(screen.queryByRole('article')).not.toBeInTheDocument()
  expect(screen.queryByText('Added.')).not.toBeInTheDocument()
})

test('a long Episode asks first; Add sends it again, Cancel drops it', async () => {
  const long = 'https://youtu.be/longlonglon'
  answers[long] = { status: 409, body: { confirm: 'This is 10 h long and will take a while. Add anyway?' } }
  render(<App />)
  pasteInto(document.body, long)
  expect(await screen.findByText('This is 10 h long and will take a while. Add anyway?')).toBeInTheDocument()

  const ask = screen.getByRole('group', { name: 'Long Episode' })
  fireEvent.click(within(ask).getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByText(/Add anyway/)).not.toBeInTheDocument()

  pasteInto(document.body, long)
  await screen.findByText(/Add anyway/)
  answers[long] = { status: 201, body: { episode } }
  const askAgain = screen.getByRole('group', { name: 'Long Episode' })
  fireEvent.click(within(askAgain).getByRole('button', { name: 'Add' }))
  expect(await screen.findByText('Added.')).toBeInTheDocument()
  expect(posted.at(-1)).toEqual({ link: long, long_ok: true })
})

test('a not-English Episode card carries the warning', async () => {
  library = [{ ...episode, warning: 'Made for English. This Transcript may be rough.' }]
  render(<App />)
  const card = await screen.findByRole('article')
  expect(card).toHaveTextContent('Made for English. This Transcript may be rough.')
})

test('the same video again opens its Hub with "Already in your library"', async () => {
  library = [episode]
  answers['https://youtu.be/1bR0gtecoHU'] = { status: 200, body: { episode, already: true } }
  render(<App />)
  pasteInto(document.body, 'https://youtu.be/1bR0gtecoHU')

  expect(await screen.findByText('Already in your library')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Databricks CEO: AGI Is Already Here' })).toBeInTheDocument()
  expect(screen.queryByPlaceholderText('Paste a YouTube podcast link')).not.toBeInTheDocument()
})

test('Open it on the toast opens the Hub', async () => {
  render(<App />)
  pasteInto(document.body, 'https://youtu.be/1bR0gtecoHU')
  fireEvent.click(await screen.findByRole('button', { name: 'Open it' }))
  await act(async () => {})
  expect(await screen.findByRole('heading', { name: 'Databricks CEO: AGI Is Already Here' })).toBeInTheDocument()
  expect(screen.queryByText('Already in your library')).not.toBeInTheDocument()
})
