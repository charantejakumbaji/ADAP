import { useEffect } from "react"
import { Navigate, Route, Routes, useLocation } from "react-router-dom"
import { AppShell } from "@/components/AppShell"
import { AccountsPage } from "@/features/accounts/AccountsPage"
import { Dashboard } from "@/features/dashboard/Dashboard"
import { ProfilePage } from "@/features/profile/ProfilePage"
import { AuthPage } from "@/features/session/AuthPage"
import { AuthProvider, useAuth } from "@/features/session/AuthProvider"
import { DemoTasksPage } from "@/features/tasks/DemoTasksPage"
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
    title.focus()
  }, [pathname])

  if (!session) {
    return (
      <Routes>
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
            {session.mode === "demo" && <Route path="/tasks" element={<DemoTasksPage />} />}
            {session.mode === "demo" && <Route path="/tasks/:taskId" element={<TaskDetailPage />} />}
            {session.mode === "demo" && <Route path="/reviews" element={<ReviewPage />} />}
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
      <AppRoutes />
    </AuthProvider>
  )
}
