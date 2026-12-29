import { useEffect, useState } from "react"
import { CircleAlert, CircleCheck, FlaskConical, Link2, LoaderCircle, Mail, RefreshCw, Trash2, Unlink2 } from "lucide-react"
import { api, errorMessage, type AccountStatus, type ConnectedAccount, type ImportedEmail } from "@/api/client"
import { ErrorNotice, Loading } from "@/components/Status"
import { GmailSourceLink } from "@/components/GmailSourceLink"
import { Alert } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { useAuth } from "@/features/session/AuthProvider"
import { dateAndTimeInIndia, dateInIndia, StatusBadge, SyncHistory } from "./SyncHistory"
import { syncPending } from "./useAccounts"
import { NoticeExtraction } from "./NoticeExtraction"

export type Removal = "disconnect" | "delete"

const accountStatus = {
  active: { label: "Ready", icon: CircleCheck, tone: "success" },
  syncing: { label: "Sync in progress", icon: LoaderCircle, tone: "info" },
  needs_reconnect: { label: "Reconnect needed", icon: Unlink2, tone: "warning" },
  error: { label: "Sync failed", icon: CircleAlert, tone: "error" },
  disconnected: { label: "Disconnected", icon: Unlink2, tone: "neutral" },
} satisfies Record<AccountStatus, Parameters<typeof StatusBadge>[0]>

function ImportedMessages({ account }: { account: ConnectedAccount }) {
  const { authenticated } = useAuth()
  const [expanded, setExpanded] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [messages, setMessages] = useState<ImportedEmail[]>()
  const [failure, setFailure] = useState("")

  useEffect(() => {
    if (!expanded) return
    let current = true
    authenticated(csrf => api.importedEmails(account.id, csrf)).then(
      response => {
        if (current) {
          // Put the interactive examples first, preserving date order within each group.
          setMessages(response.items.sort((a, b) => Number(!!b.extraction) - Number(!!a.extraction)))
          setFailure("")
        }
      },
      error => { if (current) setFailure(errorMessage(error)) },
    )
    return () => { current = false }
  }, [account.id, account.status, account.last_synced_at, attempt, authenticated, expanded])

  return (
    <details className="mt-4 rounded-md border px-3" onToggle={event => setExpanded(event.currentTarget.open)}>
      <summary className="cursor-pointer py-3 text-control font-semibold text-accent-foreground">
        View {account.is_demo ? "synthetic" : "imported"} emails ({account.message_count})
      </summary>
      {expanded && (
        <div className="border-t pb-3 pt-1">
          {failure ? (
            <ErrorNotice message={failure} retry={() => { setFailure(""); setAttempt(value => value + 1) }} />
          ) : !messages ? (
            <Loading label="Loading emails…" />
          ) : messages.length === 0 ? (
            <p className="text-muted-foreground">No emails have been imported.</p>
          ) : (
            <>
              {!account.is_demo && <p className="text-control text-muted-foreground">
                Choose the Google account for {account.email}. If Gmail cannot open a message, search that inbox by subject and date.
              </p>}
              <ul className="divide-y">
                {messages.map(message => (
                  <li key={message.id} className="py-3.5">
                    {message.is_demo && <span className="text-badge font-semibold text-accent-foreground">Synthetic email</span>}
                    <h4 className="text-control font-semibold">{message.subject || "No subject"}</h4>
                    <p className="text-caption text-muted-foreground">{message.sender} · {dateInIndia(message.received_at)}</p>
                    {message.snippet && <p className="mt-1 text-control text-muted-foreground">{message.snippet}</p>}
                    {!account.is_demo && <GmailSourceLink source={message} />}
                    {message.extraction && (
                      <NoticeExtraction
                        id={message.id}
                        subject={message.subject}
                        state={message.extraction}
                        refresh={() => setAttempt(value => value + 1)}
                        onResult={extraction => setMessages(items => items?.map(item =>
                          item.id === message.id ? { ...item, extraction } : item
                        ))}
                      />
                    )}
                  </li>
                ))}
              </ul>
              {account.message_count > messages.length && (
                <p className="text-caption text-muted-foreground">
                  Showing the latest {messages.length} imported {messages.length === 1 ? "email" : "emails"}.
                </p>
              )}
            </>
          )}
        </div>
      )}
    </details>
  )
}

function Coverage({ account }: { account: ConnectedAccount }) {
  const { coverage_start: start, coverage_end: end } = account
  if (!start || !end) return <span>No imported messages</span>
  const first = dateInIndia(start)
  const last = dateInIndia(end)
  return first === last ? <time dateTime={start}>{first}</time> : (
    <><time dateTime={start}>{first}</time> – <time dateTime={end}>{last}</time></>
  )
}

export function AccountCard({ account, title, busy, gmailEnabled, sync, reconnect, remove }: {
  account: ConnectedAccount
  title: string
  busy: boolean
  gmailEnabled: boolean
  sync: () => void
  reconnect: () => void
  remove: (kind: Removal) => void
}) {
  const latest = account.history[0]
  const running = account.status === "syncing" || syncPending(latest)
  const status = running ? "syncing" : account.status
  const reconnectNeeded = status === "needs_reconnect" || status === "disconnected"
  const disabled = busy || (!account.is_demo && !gmailEnabled)

  return (
    <section aria-labelledby={`account-${account.id}`} className="grid gap-3">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3">
            <span className="grid size-10 shrink-0 place-content-center rounded-md bg-accent text-accent-foreground">
              {account.is_demo ? <FlaskConical size={20} aria-hidden /> : <Mail size={20} aria-hidden />}
            </span>
            <div className="min-w-0">
              <h2 id={`account-${account.id}`}>{title}</h2>
              <p className="text-control text-muted-foreground">{account.email}</p>
              <p className="text-caption text-muted-foreground">
                {account.is_demo ? "Demo · Synthetic emails" : status === "active" || running ? "Live Gmail · Read-only" : "Gmail · Read-only"}
              </p>
            </div>
          </div>
          <span role="status"><StatusBadge {...accountStatus[status]} /></span>
        </div>

        <dl className="mt-5 grid gap-3 rounded-md bg-secondary px-4 py-3 min-[400px]:grid-cols-2">
          <div className="min-w-0">
            <dt className="text-caption text-muted-foreground">Last successful sync</dt>
            <dd className="mt-1 text-control font-semibold">
              {account.last_synced_at ? <time dateTime={account.last_synced_at}>{dateAndTimeInIndia(account.last_synced_at)}</time> : "Not yet synced"}
            </dd>
          </div>
          <div className="min-w-0">
            <dt className="text-caption text-muted-foreground">Coverage</dt>
            <dd className="mt-1 text-control font-semibold"><Coverage account={account} /></dd>
          </div>
        </dl>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-control text-muted-foreground">
            {account.message_count} {account.message_count === 1 ? "email" : "emails"} stored
          </p>
          {reconnectNeeded ? (
            <Button type="button" variant="outline" disabled={disabled} onClick={reconnect}>
              <Link2 size={17} aria-hidden />{account.is_demo ? "Reconnect demo inbox" : "Reconnect Gmail"}
            </Button>
          ) : (
            <Button type="button" variant="outline" disabled={disabled || running} onClick={sync}>
              <RefreshCw size={17} aria-hidden className={running ? "animate-spin" : ""} />
              {running ? "Sync in progress" : status === "error" || latest?.status === "partial" ? "Retry sync" : "Sync now"}
            </Button>
          )}
        </div>

        {status === "needs_reconnect" && (
          <Alert variant="warning" className="mt-4">
            <CircleAlert size={19} aria-hidden />
            <p>Gmail authorization expired or was revoked. Reconnect using the same inbox to resume sync.</p>
          </Alert>
        )}
        {!running && !reconnectNeeded && (status === "error" || latest?.status === "failed" || latest?.status === "partial") && (
          <Alert variant={latest?.status === "partial" ? "warning" : "destructive"} className="mt-4">
            <CircleAlert size={19} aria-hidden />
            <p>
              {latest?.status === "partial" ? "Only part of this inbox was checked." : "The last sync could not finish."}
              {" "}Previously imported emails remain available.
            </p>
          </Alert>
        )}

        {account.message_count > 0 && <ImportedMessages account={account} />}
        <div className="mt-5 flex flex-wrap gap-2 border-t pt-3">
          {status !== "disconnected" && (
            <Button type="button" variant="ghost" className="px-2" disabled={busy} onClick={() => remove("disconnect")}>
              <Unlink2 size={16} aria-hidden />Disconnect
            </Button>
          )}
          <Button type="button" variant="ghost" className="px-2 text-destructive" disabled={busy} onClick={() => remove("delete")}>
            <Trash2 size={16} aria-hidden />Delete imported data
          </Button>
        </div>
      </Card>
      <SyncHistory history={account.history} />
    </section>
  )
}
