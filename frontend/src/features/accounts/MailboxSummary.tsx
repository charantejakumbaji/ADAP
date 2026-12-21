import { ChevronRight, Link2 } from "lucide-react"
import { Link } from "react-router-dom"
import { ErrorNotice } from "@/components/Status"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { useAuth } from "@/features/session/AuthProvider"
import { dateAndTimeInIndia } from "./SyncHistory"
import { syncPending, useAccounts } from "./useAccounts"

export function MailboxSummary() {
  const { session } = useAuth()
  const { data, failure, refresh } = useAccounts()
  const accounts = data?.accounts ?? []
  const connected = accounts.filter(account => account.status !== "disconnected")
  const running = connected.filter(account => account.status === "syncing" || syncPending(account.history[0]))
  const reconnect = connected.filter(account => account.status === "needs_reconnect")
  const withIssues = connected.filter(account => account.status === "error" || account.history[0]?.status === "partial")
  const counts = [
    running.length > 0 && `${running.length} syncing`,
    reconnect.length > 0 && `${reconnect.length} need to reconnect`,
    withIssues.length > 0 && `${withIssues.length} with sync issues`,
  ].filter(Boolean)

  const lastSuccess = accounts.reduce<string | null>((latest, account) => {
    const synced = account.last_synced_at
    return synced && (!latest || Date.parse(synced) > Date.parse(latest)) ? synced : latest
  }, null)

  return (
    <Card>
      <h2 className="flex items-center gap-2"><Link2 size={19} aria-hidden />Inbox sync</h2>
      {failure && <div className="mt-3"><ErrorNotice message={failure} retry={refresh} /></div>}
      {data ? (
        <div className="mt-3 text-control" role="status">
          {connected.length === 0 ? (
            <p className="text-muted-foreground">
              {accounts.length ? "All inboxes are disconnected."
                : session?.mode === "demo" ? "No synthetic inbox connected." : "Gmail not connected."}
            </p>
          ) : (
            <p>{connected.length} {session?.mode === "demo" ? "synthetic" : "Gmail"} {connected.length === 1 ? "inbox" : "inboxes"} connected</p>
          )}
          {counts.length > 0 && <p className="mt-1 font-semibold text-warning">{counts.join(" · ")}</p>}
          {lastSuccess && <p className="mt-1 text-muted-foreground">Last successful sync <time dateTime={lastSuccess}>{dateAndTimeInIndia(lastSuccess)}</time></p>}
        </div>
      ) : !failure && <p role="status" className="mt-3 text-control text-muted-foreground">Checking inbox status…</p>}
      <div className="mt-4 border-t pt-2">
        <Button asChild variant="link">
          <Link to="/accounts">Manage connected accounts <ChevronRight size={16} aria-hidden /></Link>
        </Button>
      </div>
    </Card>
  )
}
