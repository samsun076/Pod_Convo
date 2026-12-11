import { LayoutGrid, List } from 'lucide-react'
import type { Shelf } from '@/lib/library'
import { cn } from '@/lib/utils'

export type View = 'grid' | 'list'

/** Under the paste box: a chip per Show (All first) and the Grid/List toggle. */
export function HomeFilters({
  shelves,
  total,
  show,
  onShow,
  view,
  onView,
}: {
  shelves: Shelf[]
  total: number
  show: string | null
  onShow: (show: string | null) => void
  view: View
  onView: (view: View) => void
}) {
  return (
    <div className="mt-filters-top mb-filters-bottom flex flex-wrap items-center gap-filters-gap">
      {view === 'grid' && (
        <div role="group" aria-label="Shows" className="flex flex-wrap gap-filters-gap">
          <Chip on={show === null} onClick={() => onShow(null)} name="All" count={total} />
          {shelves.map((shelf) => (
            <Chip
              key={shelf.show}
              on={show === shelf.show}
              onClick={() => onShow(shelf.show)}
              name={shelf.show}
              count={shelf.episodes.length}
            />
          ))}
        </div>
      )}
      <div role="group" aria-label="View" className="ml-auto flex rounded-lg bg-card2 p-seg-pad">
        <ViewButton on={view === 'grid'} label="Grid" onClick={() => onView('grid')}>
          <LayoutGrid aria-hidden className="size-icon-sm" />
        </ViewButton>
        <ViewButton on={view === 'list'} label="List" onClick={() => onView('list')}>
          <List aria-hidden className="size-icon-sm" />
        </ViewButton>
      </div>
    </div>
  )
}

function Chip({ on, onClick, name, count }: { on: boolean; onClick: () => void; name: string; count: number }) {
  return (
    <button
      aria-pressed={on}
      onClick={onClick}
      className={cn(
        'flex h-show-chip items-center gap-show-chip-gap rounded-pill px-show-chip-x text-show-chip font-semibold',
        on ? 'bg-ink text-background' : 'bg-chip text-chip-foreground',
      )}
    >
      {name} <span className="font-normal text-dim">{count}</span>
    </button>
  )
}

function ViewButton({
  on,
  label,
  onClick,
  children,
}: {
  on: boolean
  label: string
  onClick: () => void
  children: React.ReactNode
}) {
  return (
    <button
      aria-label={label}
      title={label}
      aria-pressed={on}
      onClick={onClick}
      className={cn(
        'grid h-view-button-height w-view-button place-items-center rounded-md text-muted-foreground',
        on && 'bg-card text-foreground shadow-seg-on',
      )}
    >
      {children}
    </button>
  )
}
