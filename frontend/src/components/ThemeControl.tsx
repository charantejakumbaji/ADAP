import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react"
import { Moon, Settings, Sun, X } from "lucide-react"
import "./theme.css"

type Theme = "light" | "dark" | "system"
const modes = [
  { value: "light", label: "Light", Icon: Sun },
  { value: "dark", label: "Dark", Icon: Moon },
] as const

const ThemeContext = createContext<{
  active: "light" | "dark"
  choose: (theme: Theme) => void
  openSettings: () => void
} | null>(null)

function useTheme() {
  const context = useContext(ThemeContext)
  if (!context) throw new Error("Missing ThemeProvider")
  return context
}

function readTheme(): Theme {
  let saved = document.documentElement.dataset.theme
  try {
    saved = localStorage.getItem("adap-theme") ?? saved
  } catch {}
  return saved === "dark" || saved === "system" ? saved : "light"
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(readTheme)
  const [device] = useState(() => window.matchMedia?.("(prefers-color-scheme: dark)"))
  const [deviceDark, setDeviceDark] = useState(device?.matches ?? false)
  const dialog = useRef<HTMLDialogElement>(null)
  const active = theme === "system" ? (deviceDark ? "dark" : "light") : theme

  useEffect(() => {
    if (!device) return
    const update = () => setDeviceDark(device.matches)
    device.addEventListener("change", update)
    return () => device.removeEventListener("change", update)
  }, [device])

  useEffect(() => {
    if (theme === "system") delete document.documentElement.dataset.theme
    else document.documentElement.dataset.theme = theme
  }, [theme])

  function choose(next: Theme) {
    setTheme(next)
    try {
      localStorage.setItem("adap-theme", next)
    } catch {
      // Keep the preference in memory if this browser blocks storage.
    }
  }

  return (
    <ThemeContext.Provider value={{ active, choose, openSettings: () => dialog.current?.showModal() }}>
      {children}
      <dialog ref={dialog} className="theme-settings" aria-labelledby="settings-title" onClick={event => {
        if (event.target === event.currentTarget) dialog.current?.close()
      }}>
        <div>
          <header>
            <h2 id="settings-title">Settings</h2>
            <button type="button" aria-label="Close settings" onClick={() => dialog.current?.close()}>
              <X size={19} aria-hidden />
            </button>
          </header>
          <fieldset aria-describedby="theme-help">
            <legend>Personalization</legend>
            <p id="theme-help">Choose a color theme. System follows your device.</p>
            <div className="theme-options">
              {[...modes, { value: "system", label: "System" } as const].map(({ value, label }) => (
                <label key={value}>
                  <span className="theme-preview" data-mode={value} aria-hidden="true" />
                  <input type="radio" name="theme" value={value} checked={theme === value} onChange={() => choose(value)} />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
        </div>
      </dialog>
    </ThemeContext.Provider>
  )
}

export function SettingsButton({ sidebar = false }: { sidebar?: boolean }) {
  const { openSettings } = useTheme()
  return (
    <button type="button" className={sidebar ? "rail-link" : "settings-button"} aria-label="Settings"
      aria-haspopup="dialog" title="Settings" onClick={openSettings}>
      <Settings size={18} aria-hidden />{sidebar && <span>Settings</span>}
    </button>
  )
}

export function ThemeControl({ withSettings = false }: { withSettings?: boolean }) {
  const { active, choose } = useTheme()
  return (
    <div className="theme-control">
      <div className="theme-switch" role="group" aria-label="Color theme">
        {modes.map(({ value, label, Icon }) => (
          <button key={value} type="button" aria-label={label + " mode"} title={label + " mode"}
            aria-pressed={active === value} onClick={() => choose(value)}>
            <Icon size={17} aria-hidden />
          </button>
        ))}
      </div>
      {withSettings && <SettingsButton />}
    </div>
  )
}
