/**
 * Is the server gone? When the live-updates stream drops and the server doesn't answer, yes.
 * Then it reloads the page as soon as the server is back: when the stream says hello again (the browser's
 * own retry, which keeps going in a background window), or when asking every second gets an answer.
 */
import { useEffect, useState } from 'react'
import { onLive } from './live'

async function reachable(): Promise<boolean> {
  try {
    return (await fetch('/api/problems', { cache: 'no-store' })).ok
  } catch {
    return false
  }
}

export function useServerGone(everyMs = 1000): boolean {
  const [gone, setGone] = useState(false)
  useEffect(() => onLive('dropped', async () => !(await reachable()) && setGone(true)), [])
  useEffect(() => {
    if (!gone) return
    const offHello = onLive('hello', () => location.reload())
    const timer = setInterval(async () => (await reachable()) && location.reload(), everyMs)
    return () => {
      offHello()
      clearInterval(timer)
    }
  }, [gone, everyMs])
  return gone
}
