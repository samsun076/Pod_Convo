import { useEffect, useState } from 'react'
import { listProblems, type Problem } from '@/lib/api'
import { onLive } from '@/lib/live'
import { ErrorDetails } from './ErrorDetails'

/** A slim banner on every page while the whole app has a problem (e.g. yt-dlp couldn't update). */
export function ProblemBanner() {
  const [problems, setProblems] = useState<Problem[]>([])
  useEffect(() => {
    listProblems().then(setProblems)
    return onLive<{ problems: Problem[] }>('problems', (data) => setProblems(data.problems))
  }, [])
  return problems.map((problem) => (
    <div
      key={problem.id}
      role="alert"
      className="border-b border-border bg-red-soft px-banner-x py-banner-y text-note"
    >
      <div className="flex items-center gap-toast-gap">
        <span aria-hidden className="size-banner-dot shrink-0 rounded-pill bg-destructive" />
        <span>
          <b className="font-semibold">{problem.message}</b> {problem.advice}
        </span>
      </div>
      <ErrorDetails details={problem.details} />
    </div>
  ))
}
