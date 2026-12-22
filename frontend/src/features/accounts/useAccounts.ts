import { useCallback, useEffect, useState } from "react"
import { api, errorMessage, type AccountList, type SyncRun } from "@/api/client"
import { useAuth } from "@/features/session/AuthProvider"
import { useRefreshReviews } from "@/components/AppShell"

export function syncPending(run?: SyncRun) {
  return run?.status === "queued" || run?.status === "running"
}

export function useAccounts() {
  const refreshReviews = useRefreshReviews()
  const { authenticated } = useAuth()
  const [data, setData] = useState<AccountList>()
  const [failure, setFailure] = useState("")
  const [attempt, setAttempt] = useState(0)

  const refresh = useCallback(() => {
    setFailure("")
    setAttempt(attempt => attempt + 1)
  }, [])

  useEffect(() => {
    let current = true
    authenticated(api.accounts).then(
      result => { if (current) setData(result) },
      error => { if (current) setFailure(errorMessage(error)) },
    )
    return () => { current = false }
  }, [authenticated, attempt])

  const running = data?.accounts.some(account => account.status === "syncing" || syncPending(account.history[0]))
  const lastSyncs = data?.accounts.filter(account => account.is_demo)
    .map(account => account.id + account.last_synced_at).join(",")
  useEffect(() => {
    if (lastSyncs !== undefined) refreshReviews()
  }, [lastSyncs, refreshReviews])
  useEffect(() => {
    if (!data?.accounts.length || failure) return
    // The dashboard and accounts page keep up with manual and scheduled syncs.
    const timer = window.setTimeout(refresh, running ? 1500 : 30000)
    return () => window.clearTimeout(timer)
  }, [data, failure, refresh, running])

  function rememberRun(run: SyncRun) {
    setData(current => current && ({
      ...current,
      accounts: current.accounts.map(account => account.id === run.account_id ? {
        ...account,
        history: [run, ...account.history.filter(item => item.id !== run.id)],
      } : account),
    }))
  }

  function forgetAccount(id: string) {
    setData(current => current && ({
      ...current, accounts: current.accounts.filter(account => account.id !== id),
    }))
  }

  return { data, failure, refresh, rememberRun, forgetAccount }
}
