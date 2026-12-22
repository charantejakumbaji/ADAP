import { useCallback, useEffect, useRef, useState } from "react"
import { ArrowLeft, Mail } from "lucide-react"
import { Link, useLocation, useParams } from "react-router-dom"
import { api, type DemoTask, type SourceRef } from "@/api/client"
import { ErrorNotice, Loading } from "@/components/Status"
import { GmailSourceLink } from "@/components/GmailSourceLink"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { formatDate, TaskFacts, TaskStatus } from "./TaskFacts"
import { TaskHistory } from "./TaskHistory"
import { TaskEditor } from "./TaskEditor"
import { useRefreshReviews } from "@/components/AppShell"
import { useTaskRead } from "./useTaskRead"

const sourceLabels: Record<string, string> = {
  CREATED: "Original notice",
  EXACT_DUPLICATE: "Duplicate notice",
  STUDENT_CONFIRMED: "Confirmed update",
  CONFIRMED_DUPLICATE: "Duplicate confirmed by you",
  KEPT_SEPARATE: "Kept as a separate task",
}

export function SourceEvidence({ source, taskId }: { source: SourceRef; taskId: string }) {
  const load = useCallback((csrf: string) => api.taskSource(source.id, taskId, csrf), [source.id, taskId])
  const { data, error, retry } = useTaskRead(load)
  if (error) return <ErrorNotice message={error} retry={retry} />
  if (!data) return <Loading label="Loading source excerpts…" />
  return (
    <div className="space-y-3">
      <h3>{data.subject}</h3>
      <GmailSourceLink source={data} />
      <div className="text-control text-muted-foreground">
        <p>From {data.sender}</p>
        <time dateTime={data.received_at}>{formatDate(data.received_at)}</time>
      </div>
      {data.expired ? <p>Excerpt expired</p>
        : !data.quotes.length ? <p>No verified quotes available.</p>
        : <>
          <h3 className="text-control">Verified quotes</h3>
          {data.quotes.map((quote, index) => (
            <blockquote key={index} className="rounded-r-sm border-l-4 border-primary bg-accent p-3 whitespace-pre-wrap">{quote}</blockquote>
          ))}
        </>}
      <p className="border-t pt-3 text-caption text-muted-foreground">Extracted by {source.provider} · {source.model}</p>
    </div>
  )
}

function SourcePanel({ task }: { task: DemoTask }) {
  const { hash, search, key } = useLocation()
  const heading = useRef<HTMLHeadingElement>(null)
  const chosen = task.sources.find(source => hash === "#source-" + source.id)
  const source = chosen ?? task.sources[0]
  useEffect(() => {
    if (chosen) heading.current?.focus()
  }, [chosen, key])

  return (
    <Card>
      <h2 ref={heading} tabIndex={-1} className="flex items-center gap-2"><Mail size={20} aria-hidden />Source email</h2>
      <p className="mt-1 mb-4 text-caption text-muted-foreground">{source?.is_demo ? "Synthetic email" : "Source"} · Read-only</p>
      {task.sources.length > 1 && (
        <nav aria-label="Linked notices" className="mb-4 grid gap-1.5">
          {task.sources.map(item => (
            <Link key={item.id} to={{ search, hash: "#source-" + item.id }}
              aria-current={source.id === item.id ? "true" : undefined}
              className="rounded-sm border p-2.5 text-control hover:bg-background aria-current:border-primary aria-current:bg-accent aria-current:text-accent-foreground">
              <strong>{sourceLabels[item.reason ?? ""] ?? "Linked notice"}</strong>
              <span className="block text-caption">{formatDate(item.received_at)}</span>
            </Link>
          ))}
        </nav>
      )}
      {source ? <SourceEvidence taskId={task.id} source={source} /> : <p>Source unavailable.</p>}
    </Card>
  )
}

export function TaskDetailPage() {
  const { taskId = "" } = useParams()
  const refreshReviews = useRefreshReviews()
  const [editing, setEditing] = useState(false)
  const [saved, setSaved] = useState("")
  const editButton = useRef<HTMLButtonElement>(null)
  const { search } = useLocation()
  const load = useCallback((csrf: string) => api.task(taskId, csrf), [taskId])
  const { data: task, error, unavailable, retry } = useTaskRead(load)
  useEffect(() => {
    if (task) document.title = task.title + " · ADAP AI"
    if (task && saved) editButton.current?.focus()
  }, [task, saved])

  return (
    <>
      <Button asChild variant="link" className="mb-2">
        <Link to={search === "?from=reviews" ? "/reviews" : "/tasks" + search}>
          <ArrowLeft size={16} aria-hidden />{search === "?from=reviews" ? "Back to review" : "Back to tasks"}
        </Link>
      </Button>
      <h1 className="mb-5">{task?.title ?? (unavailable ? "Task unavailable" : "Task details")}</h1>
      {saved && <p role="status" className="mb-4 rounded-sm bg-success-soft p-3 text-success">{saved}</p>}
      {error ? <ErrorNotice message={unavailable ? "Return to Tasks to see your available items." : error} retry={unavailable ? undefined : retry} />
        : !task ? <Loading label="Loading task…" />
        : <div className="workspace-layout">
            <Card>
              <TaskStatus task={task} />
              <h2 className="mt-4">Current task · Version {task.version}</h2>
              <TaskFacts task={task} />
              {editing ? <TaskEditor key={task.id} task={task} onCancel={() => setEditing(false)} onSaved={updated => {
                setEditing(false)
                setSaved("Saved version " + updated.version + ". Revision history updated.")
                refreshReviews()
                retry()
              }} /> : <Button ref={editButton} className="mt-4" onClick={() => {
                setSaved("")
                setEditing(true)
              }}>Edit task</Button>}
            </Card>
            <div className="min-w-0 stack:col-start-2 stack:row-span-2 stack:row-start-1">
              <SourcePanel task={task} />
            </div>
            <TaskHistory taskId={task.id} sources={task.sources} />
        </div>}
    </>
  )
}
