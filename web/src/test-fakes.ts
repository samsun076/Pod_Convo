/** Stands in for the browser's EventSource (the network edge). jsdom has none. */
export class FakeSource extends EventTarget {
  static made: FakeSource[] = []
  readyState = 1
  url: string
  constructor(url: string) {
    super()
    this.url = url
    FakeSource.made.push(this)
  }
  close() {
    this.readyState = 2
  }
  /** Push one server event to every open stream. */
  static emit(type: string, data: unknown) {
    for (const source of FakeSource.made.filter((s) => s.readyState !== 2)) {
      source.dispatchEvent(new MessageEvent(type, { data: JSON.stringify(data) }))
    }
  }
}

/** Stands in for YouTube's embedded player (window.YT from the IFrame API). */
export class FakePlayer {
  static made: FakePlayer[] = []
  videoId: string
  time = 0
  state = -1
  seeks: number[] = []
  plays = 0
  private events: { onReady?: () => void; onStateChange?: (event: { data: number }) => void }
  constructor(_element: HTMLElement, options: { videoId: string; events?: FakePlayer['events'] }) {
    this.videoId = options.videoId
    this.events = options.events ?? {}
    FakePlayer.made.push(this)
    queueMicrotask(() => this.events.onReady?.())
  }
  seekTo(seconds: number) {
    this.seeks.push(seconds)
    this.time = seconds
  }
  playVideo() {
    this.plays++
    this.setState(1)
  }
  getCurrentTime() {
    return this.time
  }
  destroy() {}
  /** The video plays on by itself and reaches `seconds`. */
  playingAt(seconds: number) {
    this.time = seconds
    this.setState(1)
  }
  private setState(state: number) {
    this.state = state
    this.events.onStateChange?.({ data: state })
  }
}

export const FakeYT = { Player: FakePlayer, PlayerState: { PLAYING: 1, PAUSED: 2, ENDED: 0 } }
