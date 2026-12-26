import { CalendarDays, CircleAlert, CircleCheck, PencilLine } from "lucide-react"
import type { DemoTask } from "@/api/client"

export function formatDate(value: string) {
  // A calendar date has no hour. Only instants are converted to India time.
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value)
  const formatted = new Intl.DateTimeFormat("en-IN", {
    day: "numeric", month: "short", year: "numeric",
    timeZone: dateOnly ? "UTC" : "Asia/Kolkata",
    ...(!dateOnly && { hour: "numeric", minute: "2-digit", hour12: true }),
  }).format(new Date(value))
  return dateOnly ? formatted : formatted + " IST"
}

export function TaskStatus({ task }: { task: DemoTask }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-caption font-semibold">
      <span className="text-muted-foreground capitalize">
        {task.category && task.category !== task.kind ? task.category + " · " : ""}{task.kind}
      </span>
      <span className="rounded-xs bg-muted px-2 py-1 capitalize">{task.progress}</span>
      {task.notice_state === "cancelled" && <span className="rounded-xs bg-danger-soft px-2 py-1 text-danger">Cancelled</span>}
      {task.notice_state === "active" && (task.review_reasons.length > 0
        ? <span className="inline-flex items-center gap-1 rounded-xs bg-warning-soft px-2 py-1 text-warning">
          <CircleAlert size={15} aria-hidden /> Needs review
        </span>
        : <span className="inline-flex items-center gap-1 rounded-xs bg-success-soft px-2 py-1 text-success">
          <CircleCheck size={15} aria-hidden /> No review flags
        </span>)}
      {task.protected_fields.length > 0 && <span className="inline-flex items-center gap-1 text-accent-foreground">
        <PencilLine size={14} aria-hidden /> Edited by you
      </span>}
    </div>
  )
}

export function TaskFacts({ task, compact = false }: { task: DemoTask; compact?: boolean }) {
  const due = task.deadline_at ?? task.deadline_date
  const unclear = task.deadline_state === "unclear"
  return (
    <>
      <p className="mt-2"><strong>Action</strong> · {task.action || "Unclear"}</p>
      <p className="mt-2 flex items-center gap-2 font-semibold">
        <CalendarDays aria-hidden size={17} />
        {due ? <time dateTime={due}>Due {formatDate(due)}</time> : unclear ? "Deadline unclear" : "No deadline specified"}
      </p>
      {task.notice_state === "active" && task.review_reasons.length > 0 && (
        <ul className="mt-4 space-y-1 rounded-sm bg-warning-soft p-3 text-control text-warning">
          {task.review_reasons.map(field => (
            <li key={field}><strong className="capitalize">{field}</strong> · {task.review_details[field] ?? "Check the source notice."}</li>
          ))}
        </ul>
      )}
      {!compact && <dl className="mt-4 grid gap-2 border-t pt-3 text-control text-muted-foreground">
        <div><dt className="inline font-semibold text-foreground">Eligibility</dt>{" "}
          <dd className="inline">Not evaluated · {task.eligibility_text ? "Notice criteria — " + task.eligibility_text : "No verified criteria saved"}</dd>
        </div>
        <div><dt className="inline font-semibold text-foreground">Priority</dt>{" "}
          <dd className="inline">Unranked · {task.notice_state === "cancelled" ? "Notice cancelled" : unclear ? "Date unclear" : "Ranking is not available yet"}</dd>
        </div>
        <div><dt className="inline font-semibold text-foreground">Extraction confidence</dt>{" "}
          <dd className="inline">Unavailable · Check the verified quotes and review flags</dd>
        </div>
      </dl>}
    </>
  )
}
