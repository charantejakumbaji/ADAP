import { clsx, type ClassValue } from "clsx"
import { extendTailwindMerge } from "tailwind-merge"

// Treat our text sizes as typography so merging a colour keeps the font size.
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: ["eyebrow", "badge", "caption", "control", "body", "input", "item", "section", "page", "cover"],
    },
  },
})

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}
