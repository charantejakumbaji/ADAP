import { useCallback } from "react"
import { History, Mail } from "lucide-react"
import { Link, useLocation } from "react-router-dom"
import { api, type Revision, type SourceRef } from "@/api/client"
import { GmailSourceLink } from "@/components/GmailSourceLink"
import { ErrorNotice, Loading } from "@/components/Status"
import { Card } from "@/components/ui/card"
import { formatDate } from "./TaskFacts"
import { useTaskRead } from "./useTaskRead"

const reasons: Record<string, string> = {
  NEW_NOTICE: "New notice",
  CONFIRMED_NOTICE: "You confirmed a change notice",
  MANUAL_CORRECTION: "You corrected the task",
  KEPT_SEPARATE: "You kept this notice as a separate task",
}

function humanize(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1).replaceAll("_", " ")
}

function displayValue(field: string, value: unknown): string {
  if (value == null) return "Not set"
  if (Array.isArray(value)) return value.length ? value.map(humanize).join(", ") : "None"
  if (typeof value === "object") {
    return Object.entries(value).map(([key, item]) => humanize(key) + " · " + displayValue(key, item)).join(", ") || "None"
  }
  if (field.endsWith("_date") || field.endsWith("_at")) return formatDate(String(value))
  if (["deadline_state", "kind", "notice_state", "progress"].includes(field)) return humanize(String(value))
  return String(value)
}

function Changes({ revision }: { revision: Revision }) {
  return (
    <dl className="mt-2 space-y-1.5 rounded-sm bg-background p-3 text-control">
      {Object.entries(revision.changed_fields).map(([field, change]) => (
        <div key={field}>
          <dt className="font-semibold">{humanize(field)}</dt>
          <dd>
            {revision.change_type !== "created" && (
              <span className="text-muted-foreground">
                <span className="sr-only">From </span>{displayValue(field, change.old)}
                <span aria-hidden> → </span><span className="sr-only"> to </span>
              </span>
            )}
            {displayValue(field, change.new)}
          </dd>
        </div>
      ))}
    </dl>
  )
}

export function TaskHistory({ taskId, sources }: { taskId: string; sources: SourceRef[] }) {
  const { search } = useLocation()
  const load = useCallback((csrf: string) => api.revisions(taskId, csrf), [taskId])
  const { data, error, retry } = useTaskRead(load)
  return (
    <Card>
      <h2 className="mb-4 flex items-center gap-2"><History size={20} aria-hidden />Revision history</h2>
      {error ? <ErrorNotice message={error} retry={retry} />
        : !data ? <Loading label="Loading history…" />
        : !data.items.length ? <p>No revisions saved.</p>
        : <>
          <ol className="ml-2 border-l-2 pl-5">
            {data.items.map(item => (
              <li key={item.version} className="relative pb-5 last:pb-0">
                <span aria-hidden className="absolute top-1 -left-[27px] size-3 rounded-full bg-primary ring-4 ring-accent" />
                <h3>Version {item.version} · {humanize(item.change_type)}</h3>
                <p className="mt-1 text-caption text-muted-foreground">
                  {item.actor === "student" ? "You" : "ADAP AI"} · <time dateTime={item.created_at}>{formatDate(item.created_at)}</time>
                </p>
                <p className="my-1.5 text-control">{reasons[item.reason_code] ?? humanize(item.reason_code.toLowerCase())}</p>
                {item.change_type === "created" ? (
                  <details>
                    <summary className="cursor-pointer py-2 text-control font-semibold text-accent-foreground">Original task fields</summary>
                    <Changes revision={item} />
                  </details>
                ) : <Changes revision={item} />}
                {item.source_id && <Link className="inline-flex min-h-11 items-center gap-2 text-control font-semibold text-link underline-offset-4 hover:underline"
                  to={{ search, hash: "#source-" + item.source_id }}>
                  <Mail size={16} aria-hidden /> View source for version {item.version}
                </Link>}
                {sources.filter(source => source.id === item.source_id).map(source =>
                  <GmailSourceLink key={source.id} source={source} />)}
              </li>
            ))}
          </ol>
          {data.items.length === 1 && <p className="mt-3 text-control text-muted-foreground">No changes since creation.</p>}
        </>}
    </Card>
  )
}
