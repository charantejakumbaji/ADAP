import { useEffect, useState } from "react"
import { ChevronDown, Monitor, Moon, Sun } from "lucide-react"

type Theme = "system" | "light" | "dark"

function readTheme(): Theme {
  let saved = document.documentElement.dataset.theme
  try {
    saved = localStorage.getItem("adap-theme") ?? saved
  } catch {}
  return saved === "light" || saved === "dark" ? saved : "system"
}

export function ThemeControl() {
  const [theme, setTheme] = useState<Theme>(readTheme)
  const Icon = theme === "dark" ? Moon : theme === "light" ? Sun : Monitor

  useEffect(() => {
    if (theme === "system") delete document.documentElement.dataset.theme
    else document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem("adap-theme", theme)
    } catch {
      // The current page can still switch themes when browser storage is unavailable.
    }
  }, [theme])

  return (
    <label className="relative inline-flex min-h-11 shrink-0 items-center rounded-sm bg-muted text-foreground">
      <Icon aria-hidden size={16} className="pointer-events-none absolute left-2.5 text-muted-foreground" />
      <select
        aria-label="Color theme"
        className="min-h-11 w-full appearance-none rounded-sm bg-transparent pl-8 pr-7 text-caption font-semibold"
        value={theme}
        onChange={event => setTheme(event.currentTarget.value as Theme)}
      >
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
      <ChevronDown aria-hidden size={14} className="pointer-events-none absolute right-2 text-muted-foreground" />
    </label>
  )
}
