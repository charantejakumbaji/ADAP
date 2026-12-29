import { useEffect } from "react"
import { Navigate, Route, Routes, useLocation } from "react-router-dom"
import { AppShell } from "@/components/AppShell"
import { ThemeProvider } from "@/components/ThemeControl"
import { AccountsPage } from "@/features/accounts/AccountsPage"
import { Dashboard } from "@/features/dashboard/Dashboard"
import { LandingPage } from "@/features/landing/LandingPage"
import { ProfilePage } from "@/features/profile/ProfilePage"
import { AuthPage } from "@/features/session/AuthPage"
import { AuthProvider, useAuth } from "@/features/session/AuthProvider"
import { TasksPage } from "@/features/tasks/TasksPage"
import { TaskDetailPage } from "@/features/tasks/TaskDetailPage"
import { ReviewPage } from "@/features/tasks/ReviewPage"

function AppRoutes() {
  const { session } = useAuth()
  const { pathname } = useLocation()

  useEffect(() => {
    const title = document.querySelector("h1")
    if (!title) return
    document.title = title.textContent + " · ADAP AI"
    title.tabIndex = -1
    title.focus({ preventScroll: true })
    if (window.scrollY && !window.location.hash) window.scrollTo({ top: 0, behavior: "instant" })
  }, [pathname])

  if (!session) {
    return (
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<AuthPage key="login" />} />
        <Route path="/register" element={<AuthPage key="register" register />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    )
  }

  const home = session.profile_complete ? "/dashboard" : "/profile/setup"
  return (
    <Routes>
      <Route element={<AppShell />}>
        {session.profile_complete ? (
          <>
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/accounts" element={<AccountsPage />} />
            <Route path="/tasks" element={<TasksPage />} />
            <Route path="/tasks/:taskId" element={<TaskDetailPage />} />
            <Route path="/reviews" element={<ReviewPage />} />
            <Route path="/profile" element={<Navigate to="/profile/edit" replace />} />
            <Route path="/profile/edit" element={<ProfilePage />} />
          </>
        ) : (
          <Route path="/profile/setup" element={<ProfilePage setup />} />
        )}
        <Route path="*" element={<Navigate to={home} replace />} />
      </Route>
    </Routes>
  )
}

export function App() {
  return (
    <AuthProvider>
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-20 focus:rounded-sm focus:bg-card focus:p-3">
        Skip to content
      </a>
      <ThemeProvider>
        <AppRoutes />
      </ThemeProvider>
    </AuthProvider>
  )
}
