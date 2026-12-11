/**
 * The Hub's divider (spec §9): the left side's share of the width, dragged between 25% and 70%.
 * Double-click resets it to 42%. The width is remembered in this browser.
 */
import { useRef, useState, type PointerEvent } from 'react'

export const MIN_LEFT = 25
export const MAX_LEFT = 70
export const DEFAULT_LEFT = 42
const KEY = 'pod_convo.hub_left'

export const clampLeft = (percent: number) => Math.min(MAX_LEFT, Math.max(MIN_LEFT, percent))

function remembered(): number {
  try {
    const saved = Number(localStorage.getItem(KEY))
    return saved ? clampLeft(saved) : DEFAULT_LEFT
  } catch {
    return DEFAULT_LEFT
  }
}

function remember(percent: number) {
  try {
    localStorage.setItem(KEY, String(percent))
  } catch {
    // private window or blocked storage: it just isn't remembered
  }
}

export function useDivider() {
  const [left, setLeft] = useState(remembered)
  const [dragging, setDragging] = useState(false)
  const hub = useRef<HTMLDivElement | null>(null)

  const at = (clientX: number) => {
    const box = hub.current?.getBoundingClientRect()
    if (!box?.width) return null
    return Math.round(clampLeft(((clientX - box.left) / box.width) * 100))
  }

  const set = (percent: number) => {
    setLeft(percent)
    remember(percent)
  }

  // While dragging, follow the pointer anywhere in the window (also over the video's iframe, which
  // the Hub makes click-through meanwhile), and remember where it is let go.
  const start = (event: PointerEvent<HTMLElement>) => {
    event.preventDefault()
    setDragging(true)
    const move = (e: globalThis.PointerEvent) => {
      const percent = at(e.clientX)
      if (percent !== null) setLeft(percent)
    }
    const stop = (e: globalThis.PointerEvent) => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', stop)
      window.removeEventListener('pointercancel', stop)
      setDragging(false)
      const percent = at(e.clientX)
      setLeft((current) => {
        const final = percent ?? current
        remember(final)
        return final
      })
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', stop)
    window.addEventListener('pointercancel', stop)
  }

  return {
    left,
    hub,
    dragging,
    handlers: {
      onPointerDown: start,
      onDoubleClick: () => set(DEFAULT_LEFT),
    },
  }
}
