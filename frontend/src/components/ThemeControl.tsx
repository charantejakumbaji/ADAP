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

export function ThemeControl({ compact = false }: { compact?: boolean }) {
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
    <label className={`theme-control ${compact ? "compact" : ""}`} title={`Color theme · ${theme}`}>
      <Icon aria-hidden size={compact ? 19 : 16} />
      <select
        aria-label="Color theme"
        className={`min-h-11 cursor-pointer appearance-none rounded-full bg-transparent text-caption font-semibold ${compact ? "w-11 opacity-0" : "pl-9 pr-7"}`}
        value={theme}
        onChange={event => setTheme(event.currentTarget.value as Theme)}
      >
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
      {!compact && <ChevronDown aria-hidden size={14} />}
    </label>
  )
}
