import { useCallback, useEffect, useRef, useState } from 'react'
import { claudeSignedIn, signInToClaude } from './api'

const RECHECK_MS = 3000 // after Sign in: how often to look again
const RECHECK_FOR_MS = 10 * 60 * 1000 // …and for how long

/**
 * Is Claude signed in (spec §8)? Checked when `open` (the Chat opens, or the Summary waits for sign-in) and on window
 * focus, and again before Send while signed out. After Sign in it looks again by itself until it is. `back`: it just
 * came back ("Send again"). Each check that finds it signed in also lets waiting Speaker names and Summaries carry on.
 */
export function useSignIn(open: boolean) {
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
