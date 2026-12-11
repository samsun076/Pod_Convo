import { ArrowUp, Bot, Check, Lock, Square, TriangleAlert } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { ErrorDetails } from '@/components/ErrorDetails'
import { TimeChip } from '@/components/TimeChip'
import { Button } from '@/components/ui/button'
import {
  askChat,
  claudeSignedIn,
  listChats,
  signInToClaude,
  stopChat,
  type Chat,
  type ChatMessage,
} from '@/lib/api'
import { onLive } from '@/lib/live'
import type { Player } from '@/lib/player'

const AI_NAMES: Record<string, string> = { claude: 'Claude' }
/** [hh:mm:ss], [h:mm:ss] or [mm:ss] in an answer: a moment in the Episode. A range ([a–b]) plays from its start. */
const RECHECK_MS = 3000 // after Sign in: how often to look again
const RECHECK_FOR_MS = 10 * 60 * 1000 // …and for how long
const FORCE_STOP_AFTER_MS = 3000 // Stop pressed and Claude still going this long: offer Force stop
const TIME = /\[(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:\s*[–-]\s*[\d:]+)?\]/g

type ChatEvent = { episode: string; chat: Chat }
type DraftEvent = { episode: string; chat: string; status: string; text: string }

/**
 * The Chat side of the Hub (spec §9 Chat): the newest Chat about this Episode, or an empty one.
 * Locked until the Transcript is done. Answers stream in live.
 */
export function ChatPane({ id, open, player }: { id: string; open: boolean; player: Player }) {
  const [chat, setChat] = useChat(id, open)
  const [text, setText] = useState('')
  const [unsent, setUnsent] = useState(false)
  const [forceFor, setForceFor] = useState<string | null>(null) // the answer that may be force-stopped
  const signIn = useSignIn(open)
  const scroller = useRef<HTMLDivElement>(null)
  const ai = AI_NAMES[chat?.ai ?? 'claude']
  const last = chat?.messages.at(-1)
  const lastKind = last?.error?.kind
  const { check } = signIn

  useEffect(() => {
    scroller.current?.scrollTo?.({ top: scroller.current.scrollHeight })
  }, [chat])

  useEffect(() => {
    if (lastKind === 'signed_out') void check() // an answer came back signed out: look again
  }, [lastKind, chat?.messages.length, check])

  if (!open) return <ChatLocked />

  const send = async () => {
    const question = text.trim()
    if (!question) return
    // Send is never disabled, but nothing goes to a signed-out Claude: the text stays in the box.
    if (signIn.signedIn === false && (await check()) === false) return
    signIn.sent()
    setText('')
    setUnsent(false)
    const got = await askChat(id, question, chat?.id)
    if (!got) {
      setText(question) // never lose what the user typed
      setUnsent(true)
      return
    }
    setChat((now) => (now?.id === got.id && now.messages.length >= got.messages.length ? now : got))
  }
  const stop = chat?.answering && !text.trim()
  const answer = chat?.answering ? `${chat.id}:${chat.messages.length}` : null // the answer being written
  const pressStop = () => {
    if (!chat || !answer) return
    void stopChat(id, chat.id)
    setTimeout(() => setForceFor(answer), FORCE_STOP_AFTER_MS)
  }
  // Signed out: the box below says so, so an answer that just said the same isn't shown twice.
  const messages = signIn.signedIn === false && lastKind === 'signed_out' ? chat!.messages.slice(0, -1) : chat?.messages
  const signInNote =
    signIn.signedIn === false ? (
      <SignInBox onSignIn={signIn.signIn} />
    ) : signIn.back ? (
      <p className="mb-chat-status-bottom flex items-center gap-note-gap text-chat-status text-muted-foreground">
        <Check aria-hidden className="size-icon-sm text-primary" />
        Signed in. Send again.
      </p>
    ) : null

  return (
    <>
      <ChatHeader name={chat?.name ?? 'New Chat'} ai={ai} />
      <div ref={scroller} className="min-h-0 flex-1 overflow-auto">
        <div className="mx-auto flex min-h-full max-w-col flex-col px-col-x pt-msgs-top pb-msgs-bottom">
          {!chat ? (
            <div className="flex flex-1 flex-col justify-center">
              <h2 className="mb-chat-empty-gap font-display text-chat-empty">Ask anything about this Episode.</h2>
              <p className="mb-chat-empty-gap text-muted-foreground">
                Answers come from the Transcript, with links back to the moment.
              </p>
              {signInNote}
            </div>
          ) : (
            messages?.map((message, i) => <Message key={i} message={message} player={player} />)
          )}
          {chat?.answering && (
            <div aria-live="polite">
              <p className="mb-chat-status-bottom flex items-center gap-note-gap text-chat-status text-muted-foreground">
                <span aria-hidden className="size-pulse animate-pulse rounded-pill bg-primary" />
                {chat.draft?.status ?? 'Waiting for Claude…'}
              </p>
              {chat.draft?.text && <Answer text={chat.draft.text} player={player} />}
            </div>
          )}
          {chat?.queued?.map((question, i) => (
            <div key={i} className="mb-bubble-bottom flex flex-col items-end gap-meta-gap">
              <div
                data-role="user"
                className="max-w-bubble rounded-lg bg-card2 px-bubble-x py-bubble-y text-bubble whitespace-pre-line opacity-55"
              >
                {question}
              </div>
              <span className="text-meta text-muted-foreground">Waiting its turn</span>
            </div>
          ))}
          {chat && signInNote}
        </div>
      </div>
      <div className="shrink-0 pb-composer-bottom">
        <div className="mx-auto max-w-col px-col-x">
          <div className="rounded-xl bg-bg2 pt-ask-top pr-ask-right pb-ask-bottom pl-ask-left shadow-ask">
            <textarea
              aria-label="Ask about this Episode"
              placeholder="Ask about this Episode…"
              value={text}
              onChange={(event) => setText(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault()
                  void send()
                }
              }}
              className="h-ask-line w-full resize-none border-0 bg-transparent text-ask outline-none"
            />
            <div className="mt-1 flex items-center">
              {stop && forceFor === answer ? (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => chat && stopChat(id, chat.id, true)}
                  className="ml-auto h-small-button-height px-small-button-x"
                >
                  Force stop
                </Button>
              ) : stop ? (
                <button
                  aria-label="Stop"
                  onClick={pressStop}
                  className="ml-auto grid size-send place-items-center rounded-pill bg-ink text-background"
                >
                  <Square aria-hidden className="size-icon-sm fill-current" />
                </button>
              ) : (
                <button
                  aria-label="Send"
                  onClick={() => void send()}
                  className="ml-auto grid size-send place-items-center rounded-pill bg-primary text-primary-foreground"
                >
                  <ArrowUp aria-hidden className="size-icon" strokeWidth={2.4} />
                </button>
              )}
            </div>
          </div>
          <p className="mt-chat-foot-top text-center text-chat-foot text-dim">
            {unsent
              ? "Pod_Convo didn't take that question. Send it again."
              : 'Answers come from the Transcript. Click ▶ to check the moment.'}
          </p>
        </div>
      </div>
    </>
  )
}

/** The newest Chat about this Episode (null: none yet), kept up to date from live events. */
function useChat(id: string, open: boolean) {
  const [chat, setChat] = useState<Chat | null>(null)
  useEffect(() => {
    if (!open) return
    let gone = false
    listChats(id).then((all) => !gone && setChat((now) => now ?? all[0] ?? null))
    const offChat = onLive<ChatEvent>('chat', (event) => {
      if (event.episode === id) setChat((now) => (!now || now.id === event.chat.id ? event.chat : now))
    })
    const offDraft = onLive<DraftEvent>('chat_draft', (event) => {
      if (event.episode !== id) return
      const draft = { status: event.status, text: event.text }
      setChat((now) => (now?.id === event.chat ? { ...now, answering: true, draft } : now))
    })
    return () => {
      gone = true
      offChat()
      offDraft()
    }
  }, [id, open])
  return [chat, setChat] as const
}

/**
 * Is Claude signed in (spec §8)? Checked when the Chat opens and on window focus, and again before Send while
 * signed out. After Sign in it looks again by itself until it is. `back`: it just came back ("Send again").
 */
function useSignIn(open: boolean) {
  const [signedIn, setSignedIn] = useState<boolean | null>(null)
  const [back, setBack] = useState(false)
  const [waiting, setWaiting] = useState(false) // Sign in was pressed
  const was = useRef<boolean | null>(null)

  const check = useCallback(async () => {
    const now = await claudeSignedIn()
    if (now === null) return null // no answer: keep what we knew
    setBack(was.current === false && now)
    was.current = now
    setSignedIn(now)
    if (now) setWaiting(false)
    return now
  }, [])

  useEffect(() => {
    if (!open) return
    void check()
    const onFocus = () => void check()
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [open, check])

  useEffect(() => {
    if (!waiting) return
    const again = setInterval(() => void check(), RECHECK_MS)
    const giveUp = setTimeout(() => setWaiting(false), RECHECK_FOR_MS)
    return () => {
      clearInterval(again)
      clearTimeout(giveUp)
    }
  }, [waiting, check])

  const signIn = () => {
    setWaiting(true)
    void signInToClaude()
  }
  return { signedIn, back, check, signIn, sent: () => setBack(false) }
}

/** "Claude isn't signed in." Sign in opens Terminal running the real `claude auth login`; never our own login. */
function SignInBox({ onSignIn }: { onSignIn: () => void }) {
  return (
    <div role="status" className="mb-answer-bottom rounded-xl bg-soft p-error-pad shadow-wait">
      <p className="flex items-center gap-note-gap font-semibold">
        <Bot aria-hidden className="size-icon shrink-0 text-primary" />
        Claude isn't signed in.
      </p>
      <p className="mt-meta-gap mb-error-gap text-muted-foreground">
        Sign in in the Terminal window that opens. Pod_Convo notices by itself.
      </p>
      <Button size="sm" onClick={onSignIn} className="h-small-button-height px-small-button-x">
        Sign in
      </Button>
    </div>
  )
}

function ChatHeader({ name, ai }: { name: string; ai?: string }) {
  return (
    <div className="flex shrink-0 items-center gap-note-gap border-b border-border px-chat-head-x py-chat-head-y">
      <span className="truncate font-semibold">{name}</span>
      {ai && <span className="shrink-0 text-meta font-medium text-muted-foreground">· {ai}</span>}
    </div>
  )
}

function Message({ message, player }: { message: ChatMessage; player: Player }) {
  if (message.role === 'user') {
    return (
      <div className="mb-bubble-bottom flex justify-end">
        <div
          data-role="user"
          className="max-w-bubble rounded-lg bg-card2 px-bubble-x py-bubble-y text-bubble whitespace-pre-line"
        >
          {message.text}
        </div>
      </div>
    )
  }
  if (message.error) {
    return (
      <div className="mb-answer-bottom rounded-xl bg-red-soft p-error-pad shadow-error">
        <p className="flex items-center gap-note-gap font-semibold">
          <TriangleAlert aria-hidden className="size-icon shrink-0 text-destructive" />
          {message.error.message}
        </p>
        <p className="mt-meta-gap text-muted-foreground">{message.error.advice}</p>
        <ErrorDetails details={message.error.details} />
      </div>
    )
  }
  return (
    <div className="mb-answer-bottom">
      <Answer text={message.text} player={player} />
      {message.stopped && <p className="text-meta text-muted-foreground">Stopped.</p>}
    </div>
  )
}

/** An answer: no bubble, reads like a clean document; its [hh:mm:ss] times are ▶ chips. */
function Answer({ text, player }: { text: string; player: Player }) {
  return (
    <div className="text-read">
      {text
        .split(/\n{2,}/)
        .filter((paragraph) => paragraph.trim())
        .map((paragraph, i) => (
          <p key={i} className="mb-answer-para whitespace-pre-line">
            {withChips(paragraph, player)}
          </p>
        ))}
    </div>
  )
}

function withChips(text: string, player: Player): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  for (const match of text.matchAll(TIME)) {
    const [, h, m, s] = match
    out.push(text.slice(last, match.index))
    out.push(<TimeChip key={match.index} seconds={Number(h ?? 0) * 3600 + Number(m) * 60 + Number(s)} player={player} />)
    last = match.index + match[0].length
  }
  out.push(text.slice(last))
  return out
}

/** Chat isn't open yet (spec §9: locked while the Transcript is being made). */
function ChatLocked() {
  return (
    <>
      <ChatHeader name="Chat" />
      <div className="flex flex-1 flex-col items-center justify-center gap-lock-gap p-lock-pad text-center text-muted-foreground">
        <div className="grid size-lock-icon place-items-center rounded-pill bg-card2">
          <Lock aria-hidden className="size-icon" />
        </div>
        <h2 className="font-display text-lock text-foreground">Chat opens when the Transcript is done.</h2>
        <p className="max-w-lock">As soon as it is, you can start asking. The Summary keeps writing in the background.</p>
      </div>
      <div className="shrink-0 pb-composer-bottom">
        <div className="mx-auto max-w-col px-col-x">
          <div className="rounded-xl bg-bg2 pt-ask-top pr-ask-right pb-ask-bottom pl-ask-left opacity-55 shadow-ask">
            <textarea
              disabled
              aria-label="Ask about this Episode"
              placeholder="Ask about this Episode…"
              className="h-ask-line w-full resize-none border-0 bg-transparent text-ask outline-none"
            />
            <div className="mt-1 flex items-center">
              <span className="ml-auto grid size-send place-items-center rounded-pill bg-card2 text-dim">
                <ArrowUp aria-hidden className="size-icon" strokeWidth={2.4} />
              </span>
            </div>
          </div>
        </div>
      </div>
    </>
  )
}
