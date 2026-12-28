import { useCallback, useEffect, useState } from "react"
import { ClipboardCheck, ClipboardList, LayoutDashboard, Link2, LogOut, UserRound } from "lucide-react"
import { NavLink, Outlet, useLocation, useOutletContext } from "react-router-dom"
import { api, errorMessage } from "@/api/client"
import { Brand, DemoBanner } from "@/components/Brand"
import { ErrorNotice } from "@/components/Status"
import { ThemeControl } from "@/components/ThemeControl"
import { Button } from "@/components/ui/button"
import { useAuth } from "@/features/session/AuthProvider"
import "./workspace.css"

type WorkspaceData = { refreshReviews: () => void; reviewCount?: number }

export function useRefreshReviews() {
  return useOutletContext<WorkspaceData>().refreshReviews
}

export function useReviewCount() {
  return useOutletContext<WorkspaceData>().reviewCount
}

export function AppShell() {
  const { session, signOut, authenticated } = useAuth()
  const { pathname } = useLocation()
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

  return (
    <div className="workspace min-h-dvh">
      <header className="workspace-header glass">
        <div className="masthead">
          <Brand />
          <nav aria-label="Workspace" className="hidden min-[1060px]:flex">
            {session.profile_complete && (
              <>
                <NavLink className="top-link" to="/dashboard"><LayoutDashboard aria-hidden size={18} />Dashboard</NavLink>
                <NavLink className="top-link" to="/tasks"><ClipboardList aria-hidden size={18} />Tasks</NavLink>
                <NavLink className="top-link" to="/reviews" aria-label={reviewLabel}>
                  <ClipboardCheck aria-hidden size={18} />Review
                  {!!count && <span className="rounded-full bg-warning-soft px-2 text-caption text-warning">{count}</span>}
                </NavLink>
                <NavLink className="top-link" to="/accounts"><Link2 aria-hidden size={18} />Connected accounts</NavLink>
              </>
            )}
            <NavLink className="top-link" to={profilePath}>
              <UserRound aria-hidden size={18} />Student profile
            </NavLink>
          </nav>
          <div className="flex items-center gap-2">
            <ThemeControl compact />
            <Button type="button" variant="ghost" className="rounded-full px-3" onClick={logout} disabled={pending}
              aria-label={pending ? "Signing out…" : "Sign out"}>
              <LogOut size={17} aria-hidden />
              <span className="hidden min-[390px]:inline">{pending ? "Signing out…" : "Sign out"}</span>
            </Button>
          </div>
        </div>
        {demo && <DemoBanner />}
      </header>
      <main id="main" className="workspace-content">
        {failure && <div className="mb-4"><ErrorNotice message={failure} /></div>}
        <Outlet context={{ refreshReviews: refresh, reviewCount: count } satisfies WorkspaceData} />
      </main>

      <nav aria-label="Mobile" className="glass fixed inset-x-2 bottom-[calc(.5rem+env(safe-area-inset-bottom))] z-10 mx-auto flex max-w-[34rem] rounded-[1.4rem] p-1 min-[1060px]:hidden">
        {session.profile_complete && (
          <>
            <NavLink className="bottom-link" to="/dashboard"><LayoutDashboard aria-hidden size={19} />Home</NavLink>
            <NavLink className="bottom-link" to="/tasks"><ClipboardList aria-hidden size={19} />Tasks</NavLink>
            <NavLink className="bottom-link" to="/reviews" aria-label={reviewLabel}>
              <ClipboardCheck aria-hidden size={19} /><span>Review{count ? " " + count : ""}</span>
            </NavLink>
            <NavLink className="bottom-link" to="/accounts"><Link2 aria-hidden size={19} />Accounts</NavLink>
          </>
        )}
        <NavLink className="bottom-link" to={profilePath}><UserRound aria-hidden size={19} />Profile</NavLink>
      </nav>
    </div>
  )
}
