import { useCallback, useEffect, useRef, useState } from 'react'
import { aiSignedIn, signInTo } from './api'

const RECHECK_MS = 3000 // after Sign in: how often to look again
const RECHECK_FOR_MS = 10 * 60 * 1000 // …and for how long

/**
 * Is the AI (`ai`: "claude" or "codex") signed in (spec §8)? Checked when `open` (the Chat opens, or the Summary waits for sign-in) and on window
 * focus, and again before Send while signed out. After Sign in it looks again by itself until it is. `back`: it just
 * came back ("Send again"). `missing`: the AI isn't installed (its official install line). Each check that finds it signed in also lets waiting Speaker names and Summaries carry on.
 */
export function useSignIn(open: boolean, ai = 'claude') {
  const [signedIn, setSignedIn] = useState<boolean | null>(null)
  const [missing, setMissing] = useState<string | null>(null) // not installed: its official one-line install
  const [back, setBack] = useState(false)
  const [waiting, setWaiting] = useState(false) // Sign in was pressed
  const was = useRef<Record<string, boolean>>({}) // what each AI said last

  const check = useCallback(async () => {
    const got = await aiSignedIn(ai)
    if (got === null) return null // no answer: keep what we knew
    setMissing(got.installed ? null : got.install_command)
    const now = got.signed_in
    if (now === null) return null // not installed, or it wouldn't say
    setBack(was.current[ai] === false && now)
    was.current[ai] = now
    setSignedIn(now)
    if (now) setWaiting(false)
    return now
  }, [ai])

  // Another AI (a Chat of another AI was picked): what we knew was about the old one.
  const [seenAi, setSeenAi] = useState(ai)
  if (ai !== seenAi) {
    setSeenAi(ai)
    setSignedIn(null)
    setMissing(null)
    setBack(false)
    setWaiting(false)
  }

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
    void signInTo(ai)
  }
  return { signedIn, missing, back, check, signIn, sent: () => setBack(false) }
}
