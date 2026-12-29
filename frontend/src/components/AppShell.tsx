import { useCallback, useEffect, useRef, useState } from "react"
import {
  BookOpen, BriefcaseBusiness, CalendarDays, ClipboardCheck, FileText, GraduationCap, House, Inbox,
  ListChecks, LogOut, Menu, PanelLeft, Search, UserRound, X,
} from "lucide-react"
import { Link, NavLink, Outlet, useLocation, useNavigate, useOutletContext } from "react-router-dom"
import { api, errorMessage } from "@/api/client"
import { Brand, DemoBanner } from "@/components/Brand"
import { ErrorNotice } from "@/components/Status"
import { SettingsButton, ThemeControl } from "@/components/ThemeControl"
import { useAuth } from "@/features/session/AuthProvider"
import "./workspace.css"

type WorkspaceData = { refreshReviews: () => void; reviewCount?: number }

export function useRefreshReviews() {
  return useOutletContext<WorkspaceData>().refreshReviews
}

export function useReviewCount() {
  return useOutletContext<WorkspaceData>().reviewCount
}

const categories = [
  { key: "assignment", name: "Assignments", Icon: BookOpen },
  { key: "exam", name: "Exams", Icon: FileText },
  { key: "internship", name: "Internships", Icon: BriefcaseBusiness },
  { key: "scholarship", name: "Scholarships", Icon: GraduationCap },
  { key: "event", name: "Events", Icon: CalendarDays },
]

export function AppShell() {
  const { session, signOut, authenticated } = useAuth()
  const { pathname, search } = useLocation()
  const navigate = useNavigate()
  const [collapsed, setCollapsed] = useState(false)
  const drawer = useRef<HTMLDialogElement>(null)
  const searchDialog = useRef<HTMLDialogElement>(null)
  const searchField = useRef<HTMLInputElement>(null)
  const selectedCategory = pathname === "/tasks" && new URLSearchParams(search).get("category")

  const openSearch = useCallback(() => {
    if (drawer.current?.open) drawer.current.close()
    searchDialog.current?.showModal()
    searchField.current?.select()
  }, [])

  useEffect(() => {
    if (!session?.profile_complete) return
    function shortcut(event: KeyboardEvent) {
      if (document.querySelector(".theme-settings[open]")) return
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        openSearch()
      }
    }
    window.addEventListener("keydown", shortcut)
    return () => window.removeEventListener("keydown", shortcut)
  }, [session?.profile_complete, openSearch])

  useEffect(() => {
    if (drawer.current?.open) drawer.current.close()
    if (searchDialog.current?.open) searchDialog.current.close()
  }, [pathname, search])
  const [count, setCount] = useState<number>()
  const [attempt, setAttempt] = useState(0)
  const refresh = useCallback(() => setAttempt(value => value + 1), [])
  useEffect(() => {
    if (!session?.profile_complete) return
    let current = true
    authenticated(api.reviewCount).then(
      result => { if (current) setCount(result.total) },
      () => { if (current) setCount(undefined) },
    )
    return () => { current = false }
  }, [authenticated, session, pathname, attempt])
  const [pending, setPending] = useState(false)
  const [failure, setFailure] = useState("")
  if (!session) return null
  const demo = session.mode === "demo"
  const reviewLabel = count ? "Review, " + count + " pending" : "Review"
  const profilePath = session.profile_complete ? "/profile/edit" : "/profile/setup"

  async function logout() {
    setFailure("")
    setPending(true)
    try {
      await signOut()
    } catch (error) {
      setFailure(errorMessage(error))
      setPending(false)
    }
  }

  function sidebar(mobile: boolean) {
    const compact = collapsed && !mobile
    return (
      <>
        <div className="rail-top">
          {!compact && <Brand />}
          {mobile ?
            <button className="icon-button" aria-label="Close menu" onClick={() => drawer.current?.close()}><X size={19} aria-hidden /></button> :
            <button className="icon-button" aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}
              aria-expanded={!compact} onClick={() => setCollapsed(!collapsed)}><PanelLeft size={19} aria-hidden /></button>}
        </div>
        <nav aria-label={mobile ? "Mobile" : "Workspace"} onClick={event => {
          if (mobile && (event.target as Element).closest("a")) drawer.current?.close()
        }}>
          {session?.profile_complete && <>
            <button className="rail-link" title="Search tasks" onClick={openSearch}>
              <Search size={18} aria-hidden /><span>Search tasks</span><kbd>Ctrl K</kbd>
            </button>
            <NavLink className="rail-link" title="Dashboard" to="/dashboard">
              <House size={18} aria-hidden /><span>Dashboard</span>
            </NavLink>
            <NavLink className="rail-link" title="Tasks" to="/tasks" aria-current={selectedCategory ? false : "page"}>
              <ListChecks size={18} aria-hidden /><span>Tasks</span>
            </NavLink>
            <NavLink className="rail-link" title="Review" to="/reviews" aria-label={reviewLabel}>
              <ClipboardCheck size={18} aria-hidden /><span>Review</span>
              {!!count && <span className="review-count">{count}</span>}
            </NavLink>
            <NavLink className="rail-link" title="Connected accounts" to="/accounts">
              <Inbox size={18} aria-hidden /><span>Connected accounts</span>
            </NavLink>
            {!compact && <div className="rail-group">
              <h2>Categories</h2>
              {categories.map(({ key, name, Icon }) => (
                <Link key={key} className="rail-link" aria-current={selectedCategory === key ? "page" : undefined}
                  to={"/tasks?category=" + key}><Icon size={17} aria-hidden />{name}</Link>
              ))}
            </div>}
          </>}
        </nav>
        <div className="rail-footer">
          <SettingsButton sidebar />
          <NavLink className="rail-link" title="Student profile" to={profilePath} onClick={() => {
            if (mobile) drawer.current?.close()
          }}>
            <UserRound size={18} aria-hidden /><span>Student profile</span>
          </NavLink>
          <button className="rail-link" title="Sign out" onClick={() => {
            if (mobile) drawer.current?.close()
            void logout()
          }} disabled={pending} aria-label={pending ? "Signing out…" : "Sign out"}>
            <LogOut size={18} aria-hidden /><span>{pending ? "Signing out…" : "Sign out"}</span>
          </button>
        </div>
      </>
    )
  }

  return (
    <div className={collapsed ? "workspace compact-rail" : "workspace"}>
      <aside className="rail desktop-rail">{sidebar(false)}</aside>
      <dialog className="drawer" ref={drawer} aria-label="Navigation" onClick={event => {
        if (event.target === event.currentTarget) drawer.current?.close()
      }}>
        <div className="rail">{sidebar(true)}</div>
      </dialog>
      <div className="workspace-body">
        <header className="workspace-header">
          <button className="icon-button menu-open" onClick={() => drawer.current?.showModal()} aria-label="Open menu">
            <Menu size={20} aria-hidden />
          </button>
          {demo ? <DemoBanner /> : <div className="mobile-brand"><Brand /></div>}
          <ThemeControl />
        </header>
        <main id="main" className="workspace-content">
          {failure && <div className="mb-4"><ErrorNotice message={failure} /></div>}
          <Outlet context={{ refreshReviews: refresh, reviewCount: count } satisfies WorkspaceData} />
        </main>
      </div>
      {session.profile_complete && (
        <dialog className="search-dialog" ref={searchDialog} aria-label="Find saved tasks" onClick={event => {
          if (event.target === event.currentTarget) searchDialog.current?.close()
        }}>
          <form role="search" onSubmit={event => {
            event.preventDefault()
            const query = searchField.current?.value.trim()
            searchDialog.current?.close()
            navigate(query ? "/tasks?q=" + encodeURIComponent(query) : "/tasks")
          }}>
            <div>
              <Search size={21} aria-hidden />
              <input type="search" aria-label="Find a task" ref={searchField} placeholder="Search by title or action" maxLength={100} />
              <button type="button" className="icon-button" aria-label="Close search" onClick={() => searchDialog.current?.close()}>
                <X size={18} aria-hidden />
              </button>
            </div>
            <button type="submit">Search saved tasks <span>Enter ↵</span></button>
          </form>
        </dialog>
      )}
    </div>
  )
}
