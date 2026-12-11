import { afterEach, expect, test, vi } from 'vitest'
import { connectEvents } from './events'

/** Stands in for the browser's EventSource (the network edge). */
class FakeSource extends EventTarget {
  static made: FakeSource[] = []
  readyState = 0
  closed = false
  url: string
  constructor(url: string) {
    super()
    this.url = url
    FakeSource.made.push(this)
  }
  close() {
    this.closed = true
    this.readyState = 2
  }
  emit(type: string, data: unknown) {
    this.dispatchEvent(new MessageEvent(type, { data: JSON.stringify(data) }))
  }
  die() {
    this.readyState = 2
    this.dispatchEvent(new Event('error'))
  }
}

afterEach(() => {
  FakeSource.made = []
  vi.useRealTimers()
})

test('delivers events and reconnects by itself after the stream dies', () => {
  vi.useFakeTimers()
  const seen: unknown[] = []
  connectEvents(
    { progress: (data) => seen.push(data) },
    { open: (url) => new FakeSource(url) as unknown as EventSource },
  )
  const first = FakeSource.made[0]
  expect(first.url).toBe('/api/events')
  first.emit('progress', { pct: 10 })

  first.die()
  vi.runAllTimers()

  const second = FakeSource.made[1]
  expect(second).toBeDefined()
  second.emit('progress', { pct: 20 })
  expect(seen).toEqual([{ pct: 10 }, { pct: 20 }])
})
