import { Play } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { listChats, listKept, thumbnailUrl, type Chat, type Episode } from '@/lib/api'
import { length, statusText } from '@/lib/format'
import { openHub } from '@/lib/route'

/** Home's big card: the thumbnail, and under it (never on it) a label, the title and whatever comes next. */
export function BigCard({
  episode,
  label,
  region,
  children,
}: {
  episode: Episode
  label: string
  region: string
  children: ReactNode
}) {
  return (
    <section
      aria-label={region}
      onClick={() => openHub(episode.id)}
      className="flex cursor-pointer flex-col overflow-hidden rounded-panel bg-big text-big-ink shadow-hairline"
    >
      <img src={thumbnailUrl(episode.id)} alt="" className="aspect-video w-full object-cover" />
      <div className="flex flex-1 flex-col gap-big-gap bg-linear-to-b from-big to-big-end px-big-x pt-big-top pb-big-bottom">
        <small className="text-label-big text-big-muted uppercase">{label}</small>
        <h2 className="font-display text-hub-title">{episode.title}</h2>
        {children}
      </div>
    </section>
  )
}

/** A round label on the big card; `bright` for its one button. */
export function BigPill({ children, bright, onClick }: { children: ReactNode; bright?: boolean; onClick?: () => void }) {
  const look = `flex h-pill items-center gap-button-gap rounded-pill px-pill-x text-button font-medium ${
    bright ? 'bg-big-ink text-big' : 'bg-big-pill backdrop-blur-glass'
  }`
  return onClick ? (
    <button
      onClick={(event) => {
        event.stopPropagation()
        onClick()
      }}
      className={look}
    >
      {children}
    </button>
  ) : (
    <span className={look}>{children}</span>
  )
}

/** Pick up where you left off: the last opened Episode, its Chats and Kept answers, and its last Chat's Recap. */
export function PickUp({ episode }: { episode: Episode }) {
  const [chats, setChats] = useState<Chat[] | null>(null)
  const [kept, setKept] = useState(0)
  useEffect(() => {
    listChats(episode.id).then(setChats)
    listKept(episode.id).then((all) => setKept(all.length))
  }, [episode.id])
  const last = chats?.find((chat) => chat.recap)

  return (
    <BigCard episode={episode} region="Pick up where you left off" label={`Pick up where you left off · ${episode.show}`}>
      <div className="mt-big-acts flex flex-wrap gap-button-gap">
        <BigPill bright onClick={() => openHub(episode.id)}>
          <Play aria-hidden className="size-icon-xs fill-current" />
          Open Hub
        </BigPill>
        {chats && <BigPill>{chats.length === 0 ? 'No Chats yet' : chats.length === 1 ? '1 Chat' : `${chats.length} Chats`}</BigPill>}
        {kept > 0 && <BigPill>{kept === 1 ? '1 Kept answer' : `${kept} Kept answers`}</BigPill>}
        <BigPill>{length(episode.duration)}</BigPill>
      </div>
      {last && (
        <p className="mt-auto line-clamp-3 border-t border-big-line pt-big-recap text-note text-big-muted">
          <b className="font-semibold text-big-ink">Last Chat · {last.name}</b> {withoutTimes(last.recap!)}
        </p>
      )}
    </BigCard>
  )
}

/** A Recap without its [hh:mm:ss] times: the card has no room for chips. */
function withoutTimes(text: string): string {
  return text.replace(/\s*\[\d{1,2}(:\d{2}){1,2}\]/g, '')
}

/** Start here: with nothing to pick up yet, the Episode to open first. */
export function StartHere({ episode }: { episode: Episode }) {
  return (
    <BigCard episode={episode} region="Start here" label={`Start here · ${episode.show}`}>
      {episode.status !== 'ready' && (
        <>
          {episode.status === 'working' && episode.progress !== null && (
            <div className="h-big-bar overflow-hidden rounded-pill bg-big-pill">
              <div className="h-full rounded-pill bg-primary transition-[width]" style={{ width: `${episode.progress}%` }} />
            </div>
          )}
          <small className="text-note font-medium text-big-muted">{statusText(episode)}</small>
        </>
      )}
      <div className="mt-big-acts flex flex-wrap gap-button-gap">
        <BigPill bright onClick={() => openHub(episode.id)}>
          <Play aria-hidden className="size-icon-xs fill-current" />
          Open Hub
        </BigPill>
        <BigPill>{length(episode.duration)}</BigPill>
      </div>
    </BigCard>
  )
}
