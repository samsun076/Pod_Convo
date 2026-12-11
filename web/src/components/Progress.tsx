import { cn } from '@/lib/utils'

/** A thin orange progress bar, 0–100. */
export function Progress({ value, className }: { value: number; className?: string }) {
  return (
    <div
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
      className={cn('h-bar overflow-hidden rounded-pill bg-line-strong', className)}
    >
      <div className="h-full rounded-pill bg-primary transition-[width]" style={{ width: `${value}%` }} />
    </div>
  )
}
