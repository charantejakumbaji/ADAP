import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react"
import { ChevronsUpDown, LogOut, Settings, UserRound } from "lucide-react"
import { NavLink } from "react-router-dom"
import { useOpenSettings } from "@/components/ThemeControl"
import { useAuth } from "@/features/session/AuthProvider"

type Props = {
  compact: boolean
  pending: boolean
  onSignOut: () => void
  closeDrawer?: () => void
}

export function ProfileMenu({ compact, pending, onSignOut, closeDrawer }: Props) {
  const { session } = useAuth()
  const openSettings = useOpenSettings()
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const id = useId()

  useEffect(() => {
    if (!open) return
    function dismiss(event: Event) {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener("pointerdown", dismiss)
    document.addEventListener("focusin", dismiss)
    return () => {
      document.removeEventListener("pointerdown", dismiss)
      document.removeEventListener("focusin", dismiss)
    }
  }, [open])

  if (!session) return null
  const demo = session.mode === "demo"
  const label = demo ? "Demo student" : session.email?.split("@")[0] || "Student"

  function close() {
    setOpen(false)
    trigger.current?.focus({ preventScroll: true })
  }

  function handleKey(event: KeyboardEvent<HTMLDivElement>) {
    if (!open) return
    if (event.key === "Escape") {
      event.preventDefault()
      close()
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault()
      const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(".profile-options :is(a, button)"))
      const index = items.indexOf(document.activeElement as HTMLElement)
      const next = event.key === "ArrowDown" ? index + 1 : index <= 0 ? items.length - 1 : index - 1
      items[next % items.length].focus()
    }
  }

  return (
    <div className="rail-footer" ref={root} onKeyDown={handleKey}>
      <button type="button" className="profile-trigger" ref={trigger} disabled={pending}
        aria-label={pending ? "Signing out…" : "Profile menu for " + label}
        aria-expanded={open} aria-controls={open ? id : undefined} title={compact ? "Profile menu" : undefined}
        onClick={event => {
          event.currentTarget.focus({ preventScroll: true })
          setOpen(!open)
        }}>
        <span className="profile-avatar" aria-hidden>{label[0].toUpperCase()}</span>
        {!compact && <>
          <span className="min-w-0 grow">
            <span className="block truncate">{label}</span>
            <span className="block text-caption text-muted-foreground">
              {pending ? "Signing out…" : demo ? "Temporary session" : "Student account"}
            </span>
          </span>
          <ChevronsUpDown className="text-muted-foreground" size={16} aria-hidden />
        </>}
      </button>
      {open && (
        <div className="profile-options" id={id} role="group" aria-label="Account options">
          {!demo && session.email && <p className="truncate" title={session.email}>{session.email}</p>}
          <NavLink to={session.profile_complete ? "/profile/edit" : "/profile/setup"} onClick={() => {
            close()
            closeDrawer?.()
          }}>
            <UserRound size={17} aria-hidden />Student profile
          </NavLink>
          <button type="button" aria-haspopup="dialog" onClick={() => {
            close()
            openSettings()
          }}>
            <Settings size={17} aria-hidden />Settings
          </button>
          <hr />
          <button type="button" onClick={() => {
            close()
            closeDrawer?.()
            onSignOut()
          }}>
            <LogOut size={17} aria-hidden />Sign out
          </button>
        </div>
      )}
    </div>
  )
}
