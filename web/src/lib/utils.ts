import { clsx, type ClassValue } from "clsx"
import { extendTailwindMerge } from "tailwind-merge"

// Tell tailwind-merge about every font size in theme.css, so `text-button` is a size, not a colour.
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: ["ui", "read", "hero", "paste", "button", "hint", "meta", "note", "card-title", "hub-title", "error-title", "details", "crumb", "ehead", "ehead-meta", "tab", "section", "label", "who", "chip", "chapter", "lock", "ask", "bubble", "chat-empty", "chat-status", "chat-foot", "avatar", "tab-count", "keep", "moment", "moment-head", "tip", "kept-q", "kept", "stopped"],
    },
  },
})

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}
