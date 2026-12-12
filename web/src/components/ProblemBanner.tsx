import { useEffect, useState } from 'react'
import { RotateCcw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { fixProblem, listProblems, type Problem } from '@/lib/api'
import { onLive } from '@/lib/live'
import { openSettings } from '@/lib/route'
import { useSignIn } from '@/lib/signin'
import { cn } from '@/lib/utils'
import { ErrorDetails } from './ErrorDetails'

/** A slim banner on every page while the whole app has a problem (spec §12): the Mac is almost full, the models
 * didn't download, yt-dlp couldn't update, or Summaries wait for an AI. Each reads like every error, with one button. */
export function ProblemBanner() {
  const [problems, setProblems] = useState<Problem[]>([])
  useEffect(() => {
    listProblems().then(setProblems)
    return onLive<{ problems: Problem[] }>('problems', (data) => setProblems(data.problems))
  }, [])
  const fix = async (id: string) => {
    const now = await fixProblem(id)
    if (now) setProblems(now)
  }
  return problems.map((problem) => (
    <div
      key={problem.id}
      role="alert"
      className={cn(
        'border-b border-border px-banner-x py-banner-y text-note',
        waits(problem) ? 'bg-amber-soft' : 'bg-red-soft',
      )}
    >
      <div className="flex items-center gap-toast-gap">
        <span
          aria-hidden
          className={cn(
            'size-banner-dot shrink-0 rounded-pill',
            waits(problem) ? 'bg-amber' : 'bg-destructive',
          )}
        />
        <span>
          <b className="font-semibold">{problem.message}</b> {problem.advice}
        </span>
        {problem.id === 'ai_signed_out' ? (
          <SignInButton ai={problem.ai ?? 'claude'} label={problem.button} />
        ) : problem.id === 'no_ai' ? (
          <Button size="sm" onClick={openSettings} className="ml-auto h-small-button-height px-small-button-x">
            {problem.button}
          </Button>
        ) : (
          <Button size="sm" variant="ghost" onClick={() => void fix(problem.id)}
            className="ml-auto h-small-button-height bg-card2 px-small-button-x">
            <RotateCcw aria-hidden className="size-icon-sm" />
            {problem.button}
          </Button>
        )}
      </div>
      <ErrorDetails details={problem.details} />
    </div>
  ))
}

/** Waiting for an AI is calm amber, not red: nothing is broken. */
const waits = (problem: Problem) => problem.id === 'ai_signed_out' || problem.id === 'no_ai'

/** Sign in: opens Terminal running the AI's own login; it looks again by itself, and once signed in the waiting
 * Summaries carry on (and the banner goes). */
function SignInButton({ ai, label }: { ai: string; label: string }) {
  const signIn = useSignIn(true, ai)
  return (
    <Button size="sm" onClick={signIn.signIn} className="ml-auto h-small-button-height px-small-button-x">
      {label}
    </Button>
  )
}
