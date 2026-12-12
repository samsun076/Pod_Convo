/** An Episode's Kept answers, kept up to date from live events (spec §9 Kept tab). */
import { useCallback, useEffect, useState } from 'react'
import { keepAnswer, letGoKept, listKept, type KeptAnswer } from './api'
import { onLive } from './live'

export type Kept = {
  /** Newest first. */
  all: KeptAnswer[]
  /** The Kept answer copied from this answer in this Chat, if any. */
  of: (chat: string, message: number) => KeptAnswer | undefined
  keep: (chat: string, message: number) => Promise<void>
  letGo: (kept: string) => Promise<void>
}

export function useKept(id: string): Kept {
  const [all, setAll] = useState<KeptAnswer[]>([])
  const refresh = useCallback(() => listKept(id).then(setAll), [id])

  useEffect(() => {
    void refresh()
    return onLive<{ episode: string; kept: KeptAnswer[] }>('kept', (event) => event.episode === id && setAll(event.kept))
  }, [id, refresh])

  return {
    all,
    of: (chat, message) => all.find((k) => k.chat === chat && k.message === message),
    keep: async (chat, message) => {
      if (await keepAnswer(id, chat, message)) await refresh()
    },
    letGo: async (kept) => {
      if (await letGoKept(id, kept)) await refresh()
    },
  }
}
