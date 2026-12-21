import { CircleAlert, CircleCheck, Clock3, LoaderCircle, type LucideIcon } from "lucide-react"
import type { SyncRun, SyncStatus } from "@/api/client"
import { Card } from "@/components/ui/card"

const time = { timeZone: "Asia/Kolkata" }
const date = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", ...time })
const clock = new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit", ...time })

export function dateInIndia(value: string) {
  return date.format(new Date(value))
}

export function dateAndTimeInIndia(value: string) {
  const timestamp = new Date(value)
  return `${date.format(timestamp)} · ${clock.format(timestamp)} IST`
}

const styles = {
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
  error: "bg-danger-soft text-destructive",
  info: "bg-info-soft text-info",
  neutral: "bg-muted text-muted-foreground",
}

export function StatusBadge({ label, icon: Icon, tone }: {
  label: string
  icon: LucideIcon
  tone: keyof typeof styles
}) {
  return (
    <span className={`inline-flex w-fit min-w-0 items-center gap-1.5 rounded-xs px-2.5 py-1 text-badge font-semibold ${styles[tone]}`}>
      <Icon size={15} aria-hidden />{label}
    </span>
  )
}

const runStatus = {
  queued: { label: "Queued", icon: Clock3, tone: "info" },
  running: { label: "Syncing", icon: LoaderCircle, tone: "info" },
  succeeded: { label: "Complete", icon: CircleCheck, tone: "success" },
  partial: { label: "Partial import", icon: CircleAlert, tone: "warning" },
  failed: { label: "Failed", icon: CircleAlert, tone: "error" },
  canceled: { label: "Canceled", icon: CircleAlert, tone: "neutral" },
} satisfies Record<SyncStatus, Parameters<typeof StatusBadge>[0]>

function runBadge(run: SyncRun): Parameters<typeof StatusBadge>[0] {
  if (run.status === "succeeded" && run.truncated) return { label: "Limited import", icon: CircleAlert, tone: "warning" }
  if (run.status === "queued" && run.retry_attempt > 0) return { label: "Retry scheduled", icon: Clock3, tone: "info" }
  return runStatus[run.status]
}

export function SyncHistory({ history }: { history: SyncRun[] }) {
  return (
    <Card>
      <h3 className="text-section">Sync history</h3>
      {history.length === 0 ? (
        <p className="mt-3 text-muted-foreground">No sync runs yet. Start a sync to see activity here.</p>
      ) : (
        <ol className="mt-3 divide-y">
          {history.map(run => <li className="py-3" key={run.id}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <time className="text-control font-semibold" dateTime={run.started_at ?? run.created_at}>
                {dateAndTimeInIndia(run.started_at ?? run.created_at)}
              </time>
              <StatusBadge {...runBadge(run)} />
            </div>
            <p className="mt-1 text-caption text-muted-foreground">
              {run.seen_count} checked · {run.imported_count} new · {run.duplicate_count} already imported
              {run.failed_count > 0 && ` · ${run.failed_count} failed`}
            </p>
            {run.mode === "resync" && <p className="mt-1 text-caption text-muted-foreground">Recent messages checked again.</p>}
            {run.truncated && <p className="mt-1 text-caption font-semibold text-warning">Sync reached the message limit.</p>}
            {run.status === "queued" && run.retry_attempt > 0 && (
              <p className="mt-1 text-caption text-muted-foreground">
                Next attempt <time dateTime={run.available_at}>{dateAndTimeInIndia(run.available_at)}</time>
              </p>
            )}
          </li>)}
        </ol>
      )}
    </Card>
  )
}
