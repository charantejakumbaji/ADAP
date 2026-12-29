import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react"
import { useLocation } from "react-router-dom"
import { api, ApiError, errorMessage, type Session } from "@/api/client"
import { ErrorNotice, Loading } from "@/components/Status"

type AuthState = {
  session: Session | null
  signIn: (session: Session) => void
  signOut: () => Promise<void>
  setProfileComplete: (complete: boolean) => void
  authenticated: <T>(action: (csrf: string) => Promise<T>) => Promise<T>
}

const AuthContext = createContext<AuthState | null>(null)

export function useAuth() {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error("Missing AuthProvider")
  return auth
}

function unauthorized(error: unknown) {
  return error instanceof ApiError && error.status === 401
}

async function restoreSession() {
  try {
    return await api.me()
  } catch (error) {
    if (!unauthorized(error)) throw error
    return api.refresh()
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const { pathname } = useLocation()
  // undefined means still restoring the session. null means signed out.
  const [session, setSession] = useState<Session | null>()
  const [failure, setFailure] = useState("")
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let current = true
    restoreSession()
      .then(user => { if (current) setSession(user) })
      .catch(error => {
        if (!current) return
        if (unauthorized(error)) setSession(null)
        else setFailure(errorMessage(error))
      })
    return () => { current = false }
  }, [attempt])

  async function signOut() {
    try {
      await api.logout()
    } catch (error) {
      if (!unauthorized(error)) throw error
    }
    setSession(null)
  }

  const authenticated = useCallback(async <T,>(action: (csrf: string) => Promise<T>) => {
    if (!session) throw new Error("Sign in first")
    try {
      return await action(session.csrf_token)
    } catch (error) {
      if (!unauthorized(error)) throw error
    }

    // Retry once, and never replay an edit under a different student's session.
    try {
      const next = await api.refresh()
      if (next.id !== session.id) throw new ApiError(401, "Sign in again.")
      setSession(current => current?.id === next.id ? next : current)
      return await action(next.csrf_token)
    } catch (error) {
      if (unauthorized(error)) setSession(null)
      throw error
    }
  }, [session])

  function setProfileComplete(complete: boolean) {
    setSession(current => current && { ...current, profile_complete: complete })
  }

  // The public introduction and its sample walkthrough work even when the API is offline.
  if (session === undefined && !(pathname === "/" && failure)) {
    return (
      <main className="mx-auto max-w-lg p-6">
        {failure ? (
          <ErrorNotice message={failure} retry={() => { setFailure(""); setAttempt(attempt + 1) }} />
        ) : <Loading label="Checking your session…" />}
      </main>
    )
  }

  return (
    <AuthContext.Provider value={{ session: session ?? null, signIn: setSession, signOut, authenticated, setProfileComplete }}>
      {children}
    </AuthContext.Provider>
  )
}
