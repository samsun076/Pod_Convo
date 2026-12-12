import { useState } from 'react'
import { thumbnailUrl } from '@/lib/api'
import { cn } from '@/lib/utils'

/** The Episode's own 16:9 thumbnail. No text on it. Blank if the folder has none. */
export function Thumbnail({ id, className }: { id: string; className?: string }) {
  const [missing, setMissing] = useState(false)
  return (
    <div className={cn('aspect-video overflow-hidden bg-card2', className)}>
      {!missing && (
        <img src={thumbnailUrl(id)} alt="" className="size-full object-cover" onError={() => setMissing(true)} />
      )}
    </div>
  )
}
