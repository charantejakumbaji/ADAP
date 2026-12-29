import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react"
import { Settings, X } from "lucide-react"
import "./theme.css"

type Theme = "light" | "dark" | "system"
const modes = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "system", label: "System" },
] as const

const SettingsContext = createContext<(() => void) | null>(null)

function readTheme(): Theme {
  let saved = document.documentElement.dataset.theme
  try {
    saved = localStorage.getItem("adap-theme") ?? saved
  } catch {}
  return saved === "dark" || saved === "system" ? saved : "light"
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(readTheme)
  const dialog = useRef<HTMLDialogElement>(null)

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
    <SettingsContext.Provider value={() => dialog.current?.showModal()}>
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
              {modes.map(({ value, label }) => (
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
    </SettingsContext.Provider>
  )
}

export function useOpenSettings() {
  const openSettings = useContext(SettingsContext)
  if (!openSettings) throw new Error("Missing ThemeProvider")
  return openSettings
}

export function SettingsButton() {
  const openSettings = useOpenSettings()
  return (
    <button type="button" className="settings-button" aria-label="Settings"
      aria-haspopup="dialog" title="Settings" onClick={openSettings}>
      <Settings size={18} aria-hidden />
    </button>
  )
}
