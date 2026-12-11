/**
 * YouTube's own embedded player (spec §3: we never host the video). Loads the IFrame API once,
 * then `usePlayer` puts a player in an element and gives back `seek` (jump there and play) and the
 * current time while it plays.
 */
import { useCallback, useEffect, useRef, useState } from 'react'

type YTPlayer = {
  seekTo(seconds: number, allowSeekAhead: boolean): void
  playVideo(): void
  getCurrentTime(): number
  destroy(): void
}
type YTNamespace = {
  Player: new (
    element: HTMLElement,
    options: {
      videoId: string
      width?: string
      height?: string
      playerVars?: Record<string, string | number>
      events?: { onReady?: () => void; onStateChange?: (event: { data: number }) => void }
    },
  ) => YTPlayer
  PlayerState: { PLAYING: number }
}

declare global {
  interface Window {
    YT?: YTNamespace
    onYouTubeIframeAPIReady?: () => void
  }
}

const API = 'https://www.youtube.com/iframe_api'
const POLL_MS = 250
let loading: Promise<YTNamespace> | undefined

function loadYouTube(): Promise<YTNamespace> {
  if (window.YT?.Player) return Promise.resolve(window.YT)
  loading ??= new Promise((resolve) => {
    const before = window.onYouTubeIframeAPIReady
    window.onYouTubeIframeAPIReady = () => {
      before?.()
      resolve(window.YT!)
    }
    const script = document.createElement('script')
    script.src = API
    document.head.append(script)
  })
  return loading
}

export type Player = {
  /** Put this on the element the player goes in. */
  ref: (element: HTMLDivElement | null) => void
  /** Jump to `seconds` and play. */
  seek: (seconds: number) => void
  /** Where the video is, in seconds; null until it has started playing. */
  time: number | null
  /** The last place `seek` jumped to (a new object each jump), so a list can scroll there. */
  jumped: { seconds: number } | null
}

export function usePlayer(videoId: string): Player {
  const [element, setElement] = useState<HTMLDivElement | null>(null)
  const player = useRef<YTPlayer | null>(null)
  const ready = useRef(false)
  const pending = useRef<number | null>(null) // a seek asked for before the player was ready
  const [time, setTime] = useState<number | null>(null)
  const [jumped, setJumped] = useState<{ seconds: number } | null>(null)
  const [playing, setPlaying] = useState(false)

  useEffect(() => {
    if (!element) return
    let gone = false
    let made: YTPlayer | null = null
    loadYouTube().then((YT) => {
      if (gone) return
      const holder = document.createElement('div')
      element.replaceChildren(holder)
      made = new YT.Player(holder, {
        videoId,
        width: '100%',
        height: '100%',
        playerVars: { rel: 0, playsinline: 1, origin: location.origin },
        events: {
          onReady: () => {
            ready.current = true
            if (pending.current !== null) {
              made?.seekTo(pending.current, true)
              made?.playVideo()
              pending.current = null
            }
          },
          onStateChange: ({ data }) => {
            setPlaying(data === YT.PlayerState.PLAYING)
            setTime(made?.getCurrentTime() ?? null)
          },
        },
      })
      player.current = made
    })
    return () => {
      gone = true
      ready.current = false
      made?.destroy()
      player.current = null
    }
  }, [element, videoId])

  useEffect(() => {
    if (!playing) return
    const timer = setInterval(() => setTime(player.current?.getCurrentTime() ?? null), POLL_MS)
    return () => clearInterval(timer)
  }, [playing])

  const seek = useCallback((seconds: number) => {
    setJumped({ seconds })
    if (!player.current || !ready.current) {
      pending.current = seconds
      return
    }
    player.current.seekTo(seconds, true)
    player.current.playVideo()
    setTime(seconds)
  }, [])

  return { ref: setElement, seek, time, jumped }
}
