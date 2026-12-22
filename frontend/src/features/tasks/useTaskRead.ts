import { useEffect, useState } from "react"
import { ApiError, errorMessage } from "@/api/client"
import { useAuth } from "@/features/session/AuthProvider"

// Each panel can load and retry separately. Ignore late responses after navigation.
export function useTaskRead<T>(load: (csrf: string) => Promise<T>) {
  const { authenticated } = useAuth()
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState<{
    request: typeof load
    attempt: number
    data?: T
    error?: string
    unavailable?: boolean
  }>()

  useEffect(() => {
    let current = true
    authenticated(load).then(
      data => { if (current) setResult({ request: load, attempt, data }) },
      error => {
        if (!current) return
        const unavailable = error instanceof ApiError && error.status === 404
        setResult({ request: load, attempt, unavailable, error: errorMessage(error) })
      },
    )
    return () => { current = false }
  }, [authenticated, load, attempt])

  const current = result?.request === load && result.attempt === attempt ? result : undefined
  return {
    data: current?.data, error: current?.error, unavailable: current?.unavailable,
    retry: () => setAttempt(value => value + 1),
  }
}
