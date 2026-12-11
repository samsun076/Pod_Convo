import {
  ArrowUp,
  ArrowUpRight,
  Bookmark,
  Bot,
  Check,
  ChevronDown,
  Copy,
  Lock,
  Plus,
  RefreshCw,
  RotateCw,
  Square,
  TriangleAlert,
} from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Answer } from '@/components/Answer'
import { ErrorMessage } from '@/components/ErrorMessage'
import { Button } from '@/components/ui/button'
import {
  askChat,
  aiName,
  deleteChat,
  leaveChat,
  listAis,
  listChats,
  renameChat,
  stopChat,
  type Ais,
  type Chat,
  type ChatContext,
  type ChatMessage,
  type TimeLink,
  type Topic,
} from '@/lib/api'
import { clock } from '@/lib/format'
import { openSettings } from '@/lib/route'
import type { Kept } from '@/lib/kept'
import { onLive } from '@/lib/live'
import type { Player } from '@/lib/player'
import { useSignIn } from '@/lib/signin'
import { cn } from '@/lib/utils'

const FORCE_STOP_AFTER_MS = 3000 // Stop pressed and the AI still going this long: offer Force stop
const COPIED_MS = 1500 // how long Copy shows its tick
const RED_AT = 0.9 // the context ring turns red this full
const TRANSCRIPT_WARN_AT = 0.7 // the Transcript alone fills this much of the AI: warn
/** Before the Summary (and its Starter questions) exists, an empty Chat offers these (spec §9). */
const PLAIN_STARTERS = ["What's the main idea?", 'What did the guest disagree with?', 'Give me the best 5 minutes']

type ChatEvent = { episode: string; chat: Chat }
type DraftEvent = { episode: string; chat: string; status: string; text: string }
type GoneEvent = { episode: string; chat: string }
/**
 * A new Chat not asked anything yet: its AI (none: the Default AI) and, from Ask about this, its Topic, or, from
 * Start fresh Chat, the Chat it continues.
 */
type Fresh = { ai?: string; topic?: Topic; continued?: { id: string; name: string } }
/** Ask about this was clicked on `topic` (`n` counts clicks, so the same Topic twice starts two Chats). */
export type AskAbout = { topic: Topic; n: number }

/**
 * The Chat side of the Hub (spec §9 Chat): one of the Episode's Chats (the newest at first), or a new empty one.
 * The header's menu lists every Chat, starts a New Chat, and renames or deletes this one. `askAbout` (Ask about this
 * on a Topic) starts a new Chat about that Topic, with the cursor in the Ask box; nothing is sent by itself.
 * Locked until the Transcript is done. Answers stream in live. An empty Chat offers the Episode's 3 Starter questions
 * (`starters`, from its Summary; plain ones until it exists); clicking one asks it at once.
 */
export function ChatPane({
  id,
  open,
  player,
  kept,
  starters,
  askAbout,
  broke = false,
  opens = 'Chat opens when the Transcript is done.',
}: {
  id: string
  open: boolean
  broke?: boolean // the Episode failed before its Transcript was done
  opens?: string // while locked: when Chat opens ("Chat opens in about 3 min.")
  player: Player
  kept: Kept
  starters?: string[] | null
  askAbout?: AskAbout | null
}) {
  const [chats, setChats] = useChats(id, open)
  const ais = useAis(open)
  const [currentId, setCurrentId] = useState<string | null>(null) // null: the newest
  const [fresh, setFresh] = useState<Fresh | null>(null)
  const [renaming, setRenaming] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [notDeleted, setNotDeleted] = useState<string | null>(null) // the Chat that couldn't be deleted
  const chat = fresh ? null : (chats.find((c) => c.id === currentId) ?? chats[0] ?? null)
  const setChat = (got: Chat) => setChats((now) => upsert(now, got, true))
  const box = useRef<HTMLTextAreaElement>(null)
  const [text, setText] = useState('')
  const [unsent, setUnsent] = useState(false)
  const [forceFor, setForceFor] = useState<string | null>(null) // the answer that may be force-stopped
  const scroller = useRef<HTMLDivElement>(null)
  const aiId = chat?.ai ?? fresh?.ai ?? ais.default ?? 'claude'
  const ai = aiName(aiId)
  const signIn = useSignIn(open, aiId)
  const last = chat?.messages.at(-1)
  const lastKind = last?.error?.kind
  const { check } = signIn

  useEffect(() => {
    scroller.current?.scrollTo?.({ top: scroller.current.scrollHeight })
  }, [chat])

  const shown = chat?.id
  useEffect(() => {
    if (!shown) return
    const away = () => leaveChat(id, shown, true)
    window.addEventListener('pagehide', away)
    return () => {
      window.removeEventListener('pagehide', away)
      leaveChat(id, shown) // the user left it: its Recap is written if it changed
    }
  }, [id, shown])

  useEffect(() => {
    if (lastKind === 'signed_out') void check() // an answer came back signed out: look again
  }, [lastKind, chat?.messages.length, check])

  // Ask about this: a new Chat about that Topic, with the cursor in the Ask box.
  const [seenAsk, setSeenAsk] = useState(askAbout)
  if (askAbout !== seenAsk) {
    setSeenAsk(askAbout)
    if (askAbout) {
      setFresh({ topic: askAbout.topic })
      setRenaming(false)
    }
  }
  useEffect(() => {
    if (askAbout) box.current?.focus()
  }, [askAbout])

  if (!open) return <ChatLocked broke={broke} opens={opens} />

  const startNew = (ai?: string) => {
    setFresh({ ai })
    setRenaming(false)
    box.current?.focus()
  }
  const startFresh = () => {
    if (!chat) return
    setFresh({ ai: chat.ai, continued: { id: chat.id, name: chat.name } })
    setRenaming(false)
    box.current?.focus()
  }
  const pick = (picked: string) => {
    setFresh(null)
    setRenaming(false)
    setCurrentId(picked)
  }
  const rename = async (name: string) => {
    setRenaming(false)
    if (!chat || !name.trim() || name.trim() === chat.name) return
    const got = await renameChat(id, chat.id, name.trim())
    if (got) setChat(got)
  }
  const remove = async () => {
    setDeleting(false)
    if (!chat) return
    if (!(await deleteChat(id, chat.id))) {
      setNotDeleted(chat.id)
      return
    }
    setNotDeleted(null)
    setChats((now) => now.filter((c) => c.id !== chat.id))
    setCurrentId(null)
  }

  /** Ask `question`: what is in the box, or (Retry) a question asked before. */
  const send = async (question = text.trim(), fromBox = true) => {
    if (!question) return
    // Send is never disabled, but nothing goes to a signed-out AI: the text stays in the box.
    if (signIn.signedIn === false && (await check()) === false) return
    signIn.sent()
    if (fromBox) setText('')
    setUnsent(false)
    // no `ai`: the Default AI (a continued Chat keeps the AI of the one it continues)
    const start = chat ? undefined : fresh?.continued ? { continued_from: fresh.continued.id } : { ai: fresh?.ai, topic: fresh?.topic }
    const got = await askChat(id, question, chat?.id, start)
    if (!got) {
      if (fromBox) setText(question) // never lose what the user typed
      setUnsent(true)
      return
    }
    setChats((now) => upsert(now, got, false))
    if (!chat) {
      setCurrentId(got.id)
      setFresh(null)
    }
  }
  const continued = chat ? chat.continued_from : fresh?.continued
  const transcriptFills = fills(chats)
  const offerFresh = !!chat?.context?.size && chat.context.used >= chat.context.size * chat.context.fresh_at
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
    signIn.missing !== null ? (
      <NotInstalledBox ai={ai} command={signIn.missing} onCheck={() => void check()} />
    ) : signIn.signedIn === false ? (
      <SignInBox ai={ai} onSignIn={signIn.signIn} />
    ) : signIn.back ? (
      <p className="mb-chat-status-bottom flex items-center gap-note-gap text-chat-status text-muted-foreground">
        <Check aria-hidden className="size-icon-sm text-primary" />
        Signed in. Send again.
      </p>
    ) : null

  return (
    <>
      <div className="flex shrink-0 items-center gap-note-gap border-b border-border px-chat-head-x py-chat-head-y">
        {renaming && chat ? (
          <RenameBox name={chat.name} onDone={(name) => void rename(name)} />
        ) : (
          <ChatMenu
            name={chat?.name ?? fresh?.topic?.title ?? 'New Chat'}
            chats={chats}
            current={chat?.id ?? null}
            ais={ais}
            onPick={pick}
            onNew={startNew}
            onRename={chat ? () => setRenaming(true) : undefined}
            onDelete={chat ? () => setDeleting(true) : undefined}
          />
        )}
        <span className="shrink-0 text-meta font-medium text-muted-foreground">· {ai}</span>
        <ContextRing context={chat?.context} ai={ai} />
      </div>
      {deleting && chat && <DeleteBox name={chat.name} onCancel={() => setDeleting(false)} onDelete={() => void remove()} />}
      {notDeleted && notDeleted === chat?.id && (
        <div className="shrink-0 px-col-x pt-msgs-top">
          <ErrorMessage
            heading={false}
            className="mx-auto max-w-col"
            icon={<TriangleAlert aria-hidden className="size-icon shrink-0 text-destructive" />}
            message="Pod_Convo couldn't delete this Chat."
            advice="It's still here. Try again in a moment."
            button={
              <Button size="sm" variant="destructive" onClick={() => setDeleting(true)} className="h-small-button-height px-small-button-x">
                Delete
              </Button>
            }
          />
        </div>
      )}
      <div ref={scroller} className="min-h-0 flex-1 overflow-auto">
        <div className="mx-auto flex min-h-full max-w-col flex-col px-col-x pt-msgs-top pb-msgs-bottom">
          {continued && (
            <p className="mb-chat-status-bottom flex items-center gap-note-gap text-chat-status text-muted-foreground">
              <RefreshCw aria-hidden className="size-icon-sm shrink-0" />
              {'gone' in continued && continued.gone ? (
                <span>Continued from “{continued.name}” (deleted)</span>
              ) : (
                <span>
                  Continued from “
                  <button onClick={() => pick(continued.id)} className="font-medium text-foreground underline hover:text-primary">
                    {continued.name}
                  </button>
                  ”
                </span>
              )}
            </p>
          )}
          {transcriptFills !== null && (
            <p role="note" className="mb-chat-status-bottom flex items-start gap-note-gap text-chat-status text-muted-foreground">
              <TriangleAlert aria-hidden className="mt-starter-icon-top size-icon-sm shrink-0 text-destructive" />
              This Transcript alone fills {transcriptFills}% of {ai}'s room, so Chats here fill up fast.
            </p>
          )}
          {!chat ? (
            <div className="flex flex-1 flex-col justify-center">
              <h2 className="mb-chat-empty-gap font-display text-chat-empty">
                {fresh?.topic ? 'Ask about this Topic.' : 'Ask anything about this Episode.'}
              </h2>
              <p className="mb-chat-empty-gap text-muted-foreground">
                {fresh?.topic ? (
                  <>
                    “{fresh.topic.title}”, {clock(fresh.topic.start)}–{clock(fresh.topic.end)}. Answers come from the
                    Transcript, with links back to the moment.
                  </>
                ) : (
                  'Answers come from the Transcript, with links back to the moment.'
                )}
              </p>
              {signInNote}
              {signIn.signedIn !== false && signIn.missing === null && (
                <ul aria-label="Starter questions" className="mt-starters-top flex flex-col gap-starters-gap">
                  {(starters?.length ? starters : PLAIN_STARTERS).map((question) => (
                    <li key={question}>
                      <button
                        onClick={() => void send(question, false)}
                        className="group flex w-full items-start gap-starter-gap rounded-lg bg-card px-starter-x py-starter-y text-left text-starter shadow-starter hover:shadow-starter-hover"
                      >
                        <ArrowUpRight
                          aria-hidden
                          className="mt-starter-icon-top size-icon-sm shrink-0 text-muted-foreground group-hover:text-primary"
                        />
                        <span>{question}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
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
                onSignIn={signIn.signIn}
              />
            ))
          )}
          {chat?.answering && (
            <div aria-live="polite">
              <p className="mb-chat-status-bottom flex items-center gap-note-gap text-chat-status text-muted-foreground">
                <span aria-hidden className="size-pulse animate-pulse rounded-pill bg-primary" />
                {chat.draft?.status ?? `Waiting for ${ai}…`}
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
          {offerFresh && (
            <div className="mb-chat-status-bottom flex items-center gap-note-gap rounded-xl bg-soft px-starter-x py-starter-y text-chat-status shadow-wait">
              <span className="text-muted-foreground">
                This Chat is getting full. A fresh one starts from its Recap; this one stays.
              </span>
              <Button size="sm" onClick={startFresh} className="ml-auto h-small-button-height shrink-0 px-small-button-x">
                Start fresh Chat
              </Button>
            </div>
          )}
          <div className="rounded-xl bg-bg2 pt-ask-top pr-ask-right pb-ask-bottom pl-ask-left shadow-ask">
            <textarea
              ref={box}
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
              : !chat && signIn.signedIn !== false
                ? 'Click a question to ask it, or type your own.'
                : 'Answers come from the Transcript. Click ▶ to check the moment.'}
          </p>
        </div>
      </div>
    </>
  )
}

/**
 * The context ring: how full this Chat is ("Context X of Y tokens, N% used"), red from 90%. Hover says it in words.
 */
function ContextRing({ context, ai }: { context?: ChatContext; ai: string }) {
  const share = context?.size ? Math.min(1, context.used / context.size) : 0
  const percent = Math.round(share * 100)
  const red = share >= RED_AT
  const said = context?.size
    ? `Context ${context.used.toLocaleString('en-US')} of ${context.size.toLocaleString('en-US')} tokens, ${percent}% used`
    : 'Context: nothing used yet'
  const around = 2 * Math.PI * 7
  return (
    <span
      className={cn('ml-auto flex shrink-0 items-center gap-keep-gap text-meta', red ? 'text-destructive' : 'text-muted-foreground')}
      title={context?.size ? `${said}. ${ai} can hold ${context.size.toLocaleString('en-US')} tokens; a fresh Chat is offered at ${Math.round(context.fresh_at * 100)}%.` : said}
    >
      <span role="img" aria-label={said} data-full={red || undefined}>
        <svg aria-hidden viewBox="0 0 18 18" className="size-ring -rotate-90">
          <circle cx="9" cy="9" r="7" fill="none" strokeWidth="2.4" className="stroke-line-strong" />
          <circle
            cx="9"
            cy="9"
            r="7"
            fill="none"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeDasharray={`${around * share} ${around}`}
            className={red ? 'stroke-destructive' : 'stroke-primary'}
          />
        </svg>
      </span>
      <span aria-hidden>{percent}%</span>
    </span>
  )
}

/** How much of its AI the Transcript alone fills, in %, if that is nearly all of it (else null). */
function fills(chats: Chat[]): number | null {
  const shares = chats.map((c) => (c.context?.size && c.context.start ? c.context.start / c.context.size : 0))
  const most = Math.max(0, ...shares)
  return most >= TRANSCRIPT_WARN_AT ? Math.round(most * 100) : null
}

/** Every Chat about this Episode, newest first, kept up to date from live events. */
function useChats(id: string, open: boolean) {
  const [chats, setChats] = useState<Chat[]>([])
  useEffect(() => {
    if (!open) return
    let gone = false
    listChats(id).then((all) => !gone && setChats((now) => now.reduce((list, c) => upsert(list, c, true), all)))
    const offChat = onLive<ChatEvent>('chat', (event) => {
      if (event.episode === id) setChats((now) => upsert(now, event.chat, true))
    })
    const offGone = onLive<GoneEvent>('chat_gone', (event) => {
      if (event.episode === id) setChats((now) => now.filter((c) => c.id !== event.chat))
    })
    const offDraft = onLive<DraftEvent>('chat_draft', (event) => {
      if (event.episode !== id) return
      const draft = { status: event.status, text: event.text }
      setChats((now) => now.map((c) => (c.id === event.chat ? { ...c, answering: true, draft } : c)))
    })
    return () => {
      gone = true
      offChat()
      offGone()
      offDraft()
    }
  }, [id, open])
  return [chats, setChats] as const
}

/**
 * `chats` with `chat` in its place, newest first. `newer`: `chat` is the latest word on it (a live event); else (the
 * reply to a question) it is kept only if it has no fewer messages than the copy already there.
 */
function upsert(chats: Chat[], chat: Chat, newer: boolean): Chat[] {
  const there = chats.find((c) => c.id === chat.id)
  if (there && !newer && there.messages.length >= chat.messages.length) return chats
  return [...chats.filter((c) => c.id !== chat.id), chat].sort((a, b) => Date.parse(b.started) - Date.parse(a.started))
}

/** The AIs set up for Chats, and the Default AI. */
function useAis(open: boolean): Ais {
  const [ais, setAis] = useState<Ais>({ ais: [], default: null })
  useEffect(() => {
    if (!open) return
    let gone = false
    listAis().then((got) => !gone && setAis(got))
    return () => {
      gone = true
    }
  }, [open])
  return ais
}

/**
 * The Chat's name, as a menu: every Chat in the Episode (newest first, each with its Recap), New Chat (with the
 * Default AI first, then any other AI set up), and Rename and Delete for this Chat.
 */
function ChatMenu({
  name,
  chats,
  current,
  ais,
  onPick,
  onNew,
  onRename,
  onDelete,
}: {
  name: string
  chats: Chat[]
  current: string | null
  ais: Ais
  onPick: (chat: string) => void
  onNew: (ai?: string) => void
  onRename?: () => void
  onDelete?: () => void
}) {
  const [open, setOpen] = useState(false)
  const holder = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const away = (event: Event) => !holder.current?.contains(event.target as Node) && setOpen(false)
    const escape = (event: KeyboardEvent) => event.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', away)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('mousedown', away)
      document.removeEventListener('keydown', escape)
    }
  }, [open])
  const choose = (then: () => void) => () => {
    setOpen(false)
    then()
  }
  const newOnes = [...ais.ais].sort((a, b) => Number(b.id === ais.default) - Number(a.id === ais.default))
  const item = 'block w-full rounded-md px-menu-item-x py-menu-item-y text-left hover:bg-card2'
  return (
    <div ref={holder} className="relative min-w-0">
      <button
        aria-label={`Chat: ${name}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex max-w-full items-center gap-keep-gap rounded-md font-semibold hover:text-primary"
      >
        <span className="truncate">{name}</span>
        <ChevronDown aria-hidden className="size-icon-sm shrink-0" />
      </button>
      {open && (
        <ul
          role="menu"
          aria-label="Chats"
          className="absolute top-full left-0 z-50 mt-tip-edge max-h-menu-height w-tip-width overflow-auto rounded-lg bg-popover p-menu-pad text-popover-foreground shadow-tip"
        >
          {chats.map((c) => (
            <li key={c.id} role="none">
              <ChatItem
                chat={c}
                current={c.id === current}
                onPick={choose(() => onPick(c.id))}
                className={cn(item, c.id === current && 'bg-card2 text-primary')}
              />
            </li>
          ))}
          {!!chats.length && <li role="separator" className="my-menu-pad border-t border-border" />}
          {(newOnes.length ? newOnes : [null]).map((ai) => (
            <li key={ai?.id ?? 'new'} role="none">
              <button
                role="menuitem"
                onClick={choose(() => onNew(ai && ai.id !== ais.default ? ai.id : undefined))}
                className={item}
              >
                <b className="flex items-center gap-keep-gap font-semibold">
                  <Plus aria-hidden className="size-icon-sm" />
                  New Chat
                </b>
                {ai && <small className="block text-meta text-muted-foreground">Uses {ai.name}</small>}
              </button>
            </li>
          ))}
          {onRename && onDelete && (
            <>
              <li role="separator" className="my-menu-pad border-t border-border" />
              <li role="none">
                <button role="menuitem" onClick={choose(onRename)} className={item}>
                  Rename
                </button>
              </li>
              <li role="none">
                <button role="menuitem" onClick={choose(onDelete)} className={cn(item, 'text-destructive')}>
                  Delete
                </button>
              </li>
            </>
          )}
        </ul>
      )}
    </div>
  )
}

/** A Chat in the menu: its name; hovering (or focusing) it shows its Recap beside the menu. */
function ChatItem({ chat, current, onPick, className }: { chat: Chat; current: boolean; onPick: () => void; className: string }) {
  const tip = useId()
  const [near, setNear] = useState<DOMRect | null>(null) // where the item is, while hovered
  const show = (event: { currentTarget: HTMLElement }) => {
    if (chat.recap) setNear(event.currentTarget.getBoundingClientRect())
  }
  const hide = () => setNear(null)
  return (
    <>
      <button
        role="menuitem"
        aria-current={current || undefined}
        aria-describedby={near ? tip : undefined}
        onClick={onPick}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        className={className}
      >
        <b className="block truncate font-semibold">{chat.name}</b>
      </button>
      {near &&
        createPortal(
          <span
            role="tooltip"
            id={tip}
            style={{
              // beside the menu, inside the window
              left: `min(calc(${near.right}px + var(--spacing-tip-edge)), calc(100vw - var(--spacing-tip-width) - var(--spacing-tip-edge)))`,
              top: `${near.top}px`,
            }}
            className="pointer-events-none fixed z-50 w-tip-width rounded-lg bg-popover p-tip text-tip text-popover-foreground shadow-tip"
          >
            <b className="block font-semibold">Recap</b>
            {chat.recap}
          </span>,
          document.body,
        )}
    </>
  )
}

/** The Chat's name as a box to type a new one: Enter or leaving it saves, Escape keeps the old name. */
function RenameBox({ name, onDone }: { name: string; onDone: (name: string) => void }) {
  const [value, setValue] = useState(name)
  const done = useRef(false)
  const finish = (to: string) => {
    if (done.current) return
    done.current = true
    onDone(to)
  }
  return (
    <input
      autoFocus
      aria-label="Chat name"
      value={value}
      onChange={(event) => setValue(event.target.value)}
      onFocus={(event) => event.target.select()}
      onKeyDown={(event) => {
        if (event.key === 'Enter') finish(value)
        if (event.key === 'Escape') finish(name)
      }}
      onBlur={() => finish(value)}
      className="min-w-0 flex-1 rounded-md bg-bg2 px-menu-item-x font-semibold shadow-ask outline-none"
    />
  )
}

/** "Are you sure?" before a Chat goes to the Trash. */
function DeleteBox({ name, onCancel, onDelete }: { name: string; onCancel: () => void; onDelete: () => void }) {
  return (
    <div className="absolute inset-0 z-40 grid place-items-center bg-scrim p-lock-pad">
      <div
        role="alertdialog"
        aria-modal="true"
        aria-label="Delete this Chat?"
        className="w-full max-w-lock rounded-xl bg-popover p-error-pad text-popover-foreground shadow-tip"
      >
        <p className="font-semibold">Delete “{name}”?</p>
        <p className="mt-meta-gap mb-error-gap text-muted-foreground">
          Its files go to the Trash. Kept answers from it stay.
        </p>
        <div className="flex justify-end gap-note-gap">
          <Button autoFocus size="sm" variant="secondary" onClick={onCancel} className="h-small-button-height px-small-button-x">
            Cancel
          </Button>
          <Button size="sm" variant="destructive" onClick={onDelete} className="h-small-button-height px-small-button-x">
            Delete
          </Button>
        </div>
      </div>
    </div>
  )
}

/** No `claude` (or `codex`) on this Mac: its official one-line install, with Copy, and Check again. The app never
 * installs someone else's tool. */
function NotInstalledBox({ ai, command, onCheck }: { ai: string; command: string; onCheck: () => void }) {
  return (
    <ErrorMessage
      heading={false}
      wait
      className="mb-answer-bottom"
      icon={<Bot aria-hidden className="size-icon shrink-0 text-primary" />}
      message={`Pod_Convo couldn't find ${ai}.`}
      advice="Install it with this line in Terminal, then Check again."
      button={
        <>
          <code className="min-w-0 flex-1 truncate rounded-md bg-background px-details-pad py-meta-gap font-mono text-details">
            {command}
          </code>
          <CopyButton text={command} />
          <Button size="sm" onClick={onCheck} className="h-small-button-height shrink-0 px-small-button-x">
            Check again
          </Button>
        </>
      }
    />
  )
}

/** "Claude isn't signed in." Sign in opens Terminal running the real `claude auth login` (or `codex login`); never our
 * own login. */
function SignInBox({ ai, onSignIn }: { ai: string; onSignIn: () => void }) {
  return (
    <ErrorMessage
      heading={false}
      wait
      className="mb-answer-bottom"
      icon={<Bot aria-hidden className="size-icon shrink-0 text-primary" />}
      message={`${ai} isn't signed in.`}
      advice="Sign in in the Terminal window that opens. Pod_Convo notices by itself."
      button={
        <Button size="sm" onClick={onSignIn} className="h-small-button-height px-small-button-x">
          Sign in
        </Button>
      }
    />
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
  onSignIn,
}: {
  message: ChatMessage
  player: Player
  kept?: { id: string }
  onKeep: () => void
  onLetGo: (kept: string) => void
  onRetry: () => void
  onSignIn: () => void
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
    const { kind } = message.error
    // One main button: Sign in · Open Settings (too big) · none (a usage limit: ask again once it resets) · Retry.
    const small = 'h-small-button-height px-small-button-x'
    const button =
      kind === 'signed_out' ? (
        <Button size="sm" onClick={onSignIn} className={small}>Sign in</Button>
      ) : kind === 'too_big' ? (
        <Button size="sm" onClick={openSettings} className={small}>Open Settings</Button>
      ) : kind === 'usage_limit' ? undefined : (
        <Button size="sm" variant="destructive" onClick={onRetry} className={small}>
          <RotateCw aria-hidden className="size-icon-sm" />
          Retry
        </Button>
      )
    return (
      <ErrorMessage
        heading={false}
        wait={kind === 'signed_out' || kind === 'usage_limit'}
        className="mb-answer-bottom"
        icon={<TriangleAlert aria-hidden className="size-icon shrink-0 text-destructive" />}
        message={message.error.message}
        advice={message.error.advice}
        button={button}
        details={message.error.details}
      />
    )
  }
  return (
    <div>
      {message.compacted && (
        <p className="mb-chat-status-bottom flex items-center gap-note-gap text-meta text-muted-foreground before:h-px before:flex-1 before:bg-border after:h-px after:flex-1 after:bg-border">
          Context compacted
        </p>
      )}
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
function ChatLocked({ broke, opens }: { broke: boolean; opens: string }) {
  return (
    <>
      <ChatHeader name="Chat" />
      <div className="flex flex-1 flex-col items-center justify-center gap-lock-gap p-lock-pad text-center text-muted-foreground">
        <div className="grid size-lock-icon place-items-center rounded-pill bg-card2">
          <Lock aria-hidden className="size-icon" />
        </div>
        <h2 className="font-display text-lock text-foreground">
          {broke ? 'No Chat for this Episode yet.' : opens}
        </h2>
        <p className="max-w-lock">
          {broke
            ? 'Chat needs the Transcript. Retry on the left.'
            : 'As soon as it is, you can start asking. The Summary keeps writing in the background.'}
        </p>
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
