import { clsx, type ClassValue } from "clsx"
import { extendTailwindMerge } from "tailwind-merge"

// Tell tailwind-merge about the font sizes in theme.css, so `text-button` is a size, not a colour.
const twMerge = extendTailwindMerge({
  extend: { theme: { text: ["ui", "read", "hero", "paste", "button", "hint"] } },
})

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}
