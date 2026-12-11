import { ArrowUp, Bookmark, Bot, Check, Copy, Lock, RotateCw, Square, TriangleAlert } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Answer } from '@/components/Answer'
import { ErrorDetails } from '@/components/ErrorDetails'
import { Button } from '@/components/ui/button'
import {
  askChat,
  claudeSignedIn,
  listChats,
  signInToClaude,
  stopChat,
  type Chat,
  type ChatMessage,
  type TimeLink,
} from '@/lib/api'
import { clock } from '@/lib/format'
import type { Kept } from '@/lib/kept'
import { onLive } from '@/lib/live'
import type { Player } from '@/lib/player'
import { cn } from '@/lib/utils'

const AI_NAMES: Record<string, string> = { claude: 'Claude' }
const RECHECK_MS = 3000 // after Sign in: how often to look again
const RECHECK_FOR_MS = 10 * 60 * 1000 // …and for how long
const FORCE_STOP_AFTER_MS = 3000 // Stop pressed and Claude still going this long: offer Force stop
const COPIED_MS = 1500 // how long Copy shows its tick

type ChatEvent = { episode: string; chat: Chat }
type DraftEvent = { episode: string; chat: string; status: string; text: string }

/**
 * The Chat side of the Hub (spec §9 Chat): the newest Chat about this Episode, or an empty one.
 * Locked until the Transcript is done. Answers stream in live.
 */
export function ChatPane({ id, open, player, kept }: { id: string; open: boolean; player: Player; kept: Kept }) {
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

  /** Ask `question`: what is in the box, or (Retry) a question asked before. */
  const send = async (question = text.trim(), fromBox = true) => {
    if (!question) return
    // Send is never disabled, but nothing goes to a signed-out Claude: the text stays in the box.
    if (signIn.signedIn === false && (await check()) === false) return
    signIn.sent()
    if (fromBox) setText('')
    setUnsent(false)
    const got = await askChat(id, question, chat?.id)
    if (!got) {
      if (fromBox) setText(question) // never lose what the user typed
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
            messages?.map((message, i) => (
              <Message
                key={i}
                message={message}
                player={player}
                kept={kept.of(chat.id, i)}
                onKeep={() => void kept.keep(chat.id, i)}
                onLetGo={(keptId) => void kept.letGo(keptId)}
                onRetry={() => {
                  const question = chat.messages.slice(0, i).findLast((m) => m.role === 'user')
                  if (question) void send(question.text, false)
                }}
              />
            ))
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

function Message({
  message,
  player,
  kept,
  onKeep,
  onLetGo,
  onRetry,
}: {
  message: ChatMessage
  player: Player
  kept?: { id: string }
  onKeep: () => void
  onLetGo: (kept: string) => void
  onRetry: () => void
}) {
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
    <div>
      <Answer text={message.text} links={message.links} player={player} />
      {message.stopped && <p className="mb-answer-para text-meta text-muted-foreground">Stopped.</p>}
      {!!message.moments?.length && <Moments moments={message.moments} player={player} />}
      <div className="mb-answer-bottom flex items-center gap-acts-gap text-muted-foreground">
        <button
          aria-pressed={!!kept}
          onClick={() => (kept ? onLetGo(kept.id) : onKeep())}
          className={cn(
            'inline-flex h-small-button-height items-center gap-keep-gap rounded-pill px-small-button-x text-keep font-medium',
            kept ? 'bg-soft text-primary' : 'text-foreground shadow-keep',
          )}
        >
          <Bookmark aria-hidden className={cn('size-keep-icon', kept && 'fill-current')} />
          {kept ? 'Kept' : 'Keep'}
        </button>
        <CopyButton text={message.text} />
        <button
          aria-label="Retry"
          title="Ask again"
          onClick={onRetry}
          className="grid size-small-button-height place-items-center rounded-lg hover:bg-card2 hover:text-foreground"
        >
          <RotateCw aria-hidden className="size-icon-sm" />
        </button>
      </div>
    </div>
  )
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    await navigator.clipboard?.writeText(text).catch(() => null)
    setCopied(true)
    setTimeout(() => setCopied(false), COPIED_MS)
  }
  return (
    <button
      aria-label="Copy"
      title={copied ? 'Copied' : 'Copy'}
      onClick={() => void copy()}
      className="grid size-small-button-height place-items-center rounded-lg hover:bg-card2 hover:text-foreground"
    >
      {copied ? <Check aria-hidden className="size-icon-sm text-green" /> : <Copy aria-hidden className="size-icon-sm" />}
    </button>
  )
}

/** 2–4 moment cards under an answer: Speaker, time and a short quote. A click plays the moment. */
function Moments({ moments, player }: { moments: TimeLink[]; player: Player }) {
  return (
    <ul aria-label="Moments" className="mb-moments-bottom grid grid-cols-[repeat(auto-fill,minmax(var(--spacing-moment-min),1fr))] gap-moments-gap">
      {moments.map((moment) => (
        <li key={moment.time}>
          <button
            onClick={() => player.seek(moment.time)}
            className="size-full rounded-md px-moment-x py-moment-y text-left text-moment shadow-hairline hover:shadow-accent-ring"
          >
            <span className="mb-moment-head flex items-center gap-moment-head-gap text-moment-head text-muted-foreground">
              <b className="font-semibold text-foreground">{moment.speaker}</b>
              <span className="font-mono">{clock(moment.time)}</span>
            </span>
            <span className="line-clamp-2 text-foreground">“{moment.quote}”</span>
          </button>
        </li>
      ))}
    </ul>
  )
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
