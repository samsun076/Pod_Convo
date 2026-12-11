/**
 * Is the server gone? When the live-updates stream drops and the server doesn't answer, yes.
 * Then it asks again every second, and reloads the page as soon as the server is back.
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
    const timer = setInterval(async () => (await reachable()) && location.reload(), everyMs)
    return () => clearInterval(timer)
  }, [gone, everyMs])
  return gone
}
