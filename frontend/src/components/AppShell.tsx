import { useCallback, useEffect, useState } from "react"
import { ChevronRight, ClipboardCheck, ClipboardList, LayoutDashboard, Link2, LogOut, UserRound } from "lucide-react"
import { Link, NavLink, Outlet, useLocation, useOutletContext } from "react-router-dom"
import { api, errorMessage } from "@/api/client"
import { Brand, DemoBanner } from "@/components/Brand"
import { ErrorNotice } from "@/components/Status"
import { ThemeControl } from "@/components/ThemeControl"
import { Button } from "@/components/ui/button"
import { useAuth } from "@/features/session/AuthProvider"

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
    <div className="min-h-dvh desktop:pl-sidebar">
      <aside className="fixed inset-y-0 left-0 hidden w-sidebar flex-col overflow-y-auto border-r bg-sidebar px-3.5 pt-6 pb-4 desktop:flex">
        <div className="mx-3 mb-3 border-b pb-5"><Brand /></div>
        <nav aria-label="Workspace" className="mt-7 space-y-1">
          <p className="mx-3 mb-2.5 text-eyebrow font-bold tracking-eyebrow text-muted-foreground uppercase">Workspace</p>
          {session.profile_complete && (
            <>
              <NavLink className="side-link" to="/dashboard">
                <LayoutDashboard aria-hidden size={19} />Dashboard
              </NavLink>
              <NavLink className="side-link" to="/tasks"><ClipboardList aria-hidden size={19} />Tasks</NavLink>
              <NavLink className="side-link" to="/reviews" aria-label={reviewLabel}>
                <ClipboardCheck aria-hidden size={19} />Review
                {!!count && <span className="ml-auto rounded-full bg-warning-soft px-2 text-caption text-warning">{count}</span>}
              </NavLink>
              <p className="mx-3 mt-5 mb-2.5 text-eyebrow font-bold tracking-eyebrow text-muted-foreground uppercase">Account</p>
              <NavLink className="side-link" to="/accounts">
                <Link2 aria-hidden size={19} />Connected accounts
              </NavLink>
            </>
          )}
          <NavLink className="side-link" to={profilePath}>
            <UserRound aria-hidden size={19} />Student profile
          </NavLink>
        </nav>
        <Link to={profilePath} className="mt-auto flex items-center gap-2.5 rounded-md border bg-card p-2.5 transition-colors hover:bg-muted">
          <span className="grid size-9 shrink-0 place-content-center rounded-full bg-accent text-accent-foreground">
            <UserRound aria-hidden size={18} />
          </span>
          <span className="min-w-0 grow text-control font-semibold">
            {demo ? "Demo student" : "Student account"}
            <span className="block truncate text-caption font-normal text-muted-foreground">
              {session.email ?? "Synthetic profile"}
            </span>
          </span>
          <ChevronRight size={16} aria-hidden />
        </Link>
      </aside>

      <header className="sticky top-0 z-10 flex min-h-15 flex-wrap items-center justify-between gap-x-2 gap-y-1 border-b bg-card px-3.5 py-2 stack:min-h-17 stack:px-[clamp(24px,3.5vw,56px)]">
        {demo ? <DemoBanner /> : (
          <>
            <div className="desktop:hidden"><Brand /></div>
            <span className="hidden text-control font-medium text-muted-foreground desktop:block">Student workspace</span>
          </>
        )}
        <div className="ml-auto flex items-center gap-1.5 stack:gap-3">
          <ThemeControl />
          <Button type="button" variant="ghost" className="px-2" onClick={logout} disabled={pending}
            aria-label={pending ? "Signing out…" : "Sign out"}>
            <LogOut size={17} aria-hidden />
            <span className="hidden min-[390px]:inline">{pending ? "Signing out…" : "Sign out"}</span>
          </Button>
        </div>
      </header>

      <main id="main" className="mx-auto max-w-[1400px] px-4 pt-6 pb-28 stack:px-[clamp(24px,3.5vw,56px)] stack:pt-8 desktop:pb-12">
        {failure && <div className="mb-4"><ErrorNotice message={failure} /></div>}
        <Outlet context={{ refreshReviews: refresh, reviewCount: count } satisfies WorkspaceData} />
      </main>

      <nav aria-label="Mobile" className="fixed inset-x-0 bottom-0 z-10 flex border-t bg-card pb-[env(safe-area-inset-bottom)] desktop:hidden">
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
