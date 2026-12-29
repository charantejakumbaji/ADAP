import { useEffect, useRef, useState, type FormEvent } from "react"
import { Link } from "react-router-dom"
import { CheckCircle2, ChevronDown } from "lucide-react"
import { api, ApiError, errorMessage, type Decision, type DemoTask, type Proposal } from "@/api/client"
import { useRefreshReviews } from "@/components/AppShell"
import { GmailSourceLink } from "@/components/GmailSourceLink"
import { ErrorNotice, Loading } from "@/components/Status"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { useAuth } from "@/features/session/AuthProvider"
import { SourceEvidence } from "./TaskDetailPage"
import { DeadlineInputs, TaskEditor } from "./TaskEditor"
import { formatDate } from "./TaskFacts"
import { useTaskRead } from "./useTaskRead"

type Done = (message: string, taskId?: string) => void

function CurrentNotice({ task }: { task: DemoTask }) {
  const source = task.sources.find(item => item.reason === "CREATED") ?? task.sources[0]
  const due = task.deadline_at ?? task.deadline_date
  return (
    <div className="min-w-0 space-y-2">
      <h3>Current task · Version {task.version}</h3>
      <Link className="font-semibold text-link underline underline-offset-4" to={"/tasks/" + task.id + "?from=reviews"}>{task.title}</Link>
      <p>{task.action ?? "Action unclear"} · {due ? "Due " + formatDate(due) : "Deadline unclear"}</p>
      {source && <SourceEvidence source={source} taskId={task.id} />}
    </div>
  )
}

function FlaggedTask({ task, done }: { task: DemoTask; done: Done }) {
  return (
    <>
      <ul className="my-3 space-y-1 text-control">
        {task.review_reasons.map(field => <li key={field}>
          <strong className="capitalize">{field}</strong> · {task.review_details[field] ?? "Check the original notice."}
        </li>)}
      </ul>
      <CurrentNotice task={task} />
      <TaskEditor task={task} onCancel={() => done("Left for later. No changes saved.")}
        onSaved={saved => done(saved.review_reasons.length
          ? "Correction saved. Other fields still need review." : "Correction saved. Review complete.", saved.id)} />
    </>
  )
}

const labels: Record<string, string> = {
  CONFIRM_EXTENSION: "Deadline extension",
  CONFIRM_CANCELLATION: "Cancellation",
  CONFIRM_DUPLICATE: "Possible duplicate",
  MISSING_TASK_DETAILS: "Missing task details",
  UNTRUSTED_INSTRUCTIONS: "Possible instructions aimed at the model",
  UNVERIFIED_DRAFT: "Draft could not be verified",
}

function CompareNotice({ proposal, done }: { proposal: Proposal; done: Done }) {
  const { authenticated } = useAuth()
  const { reason, targets, source } = proposal
  const [targetId, setTargetId] = useState(targets.length === 1 ? targets[0].id : "")
  const task = targets.find(item => item.id === targetId)
  const [choice, setChoice] = useState("")
  const [pending, setPending] = useState(false)
  const [failure, setFailure] = useState("")
  const [stale, setStale] = useState(false)
  const extension = reason === "CONFIRM_EXTENSION"
  const sourceOnly = ["MISSING_TASK_DETAILS", "UNTRUSTED_INSTRUCTIONS", "UNVERIFIED_DRAFT"].includes(reason)
  const accept = extension ? "Accept extension" : reason === "CONFIRM_CANCELLATION"
    ? "Confirm cancellation" : "Link as duplicate"

  async function decide(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    const form = new FormData(event.currentTarget)
    let body: Decision
    if (choice === "reject" || choice === "separate") {
      body = { decision: choice }
    } else if (task && choice === "confirm") {
      body = { decision: "confirm", task_id: task.id, expected_version: task.version }
      if (extension) body.deadline = {
        day: String(form.get("day")), clock: String(form.get("clock") || "") || undefined,
      }
    } else return

    setPending(true)
    setFailure("")
    try {
      const result = await authenticated(csrf => api.resolve(proposal.id, body, csrf))
      done(choice === "reject" ? "Suggestion rejected. Existing tasks are unchanged."
        : choice === "separate" ? "Saved as a separate task." : "Decision saved.", result.task_id ?? undefined)
    } catch (error) {
      setFailure(errorMessage(error))
      setStale(error instanceof ApiError && [404, 409].includes(error.status))
    } finally {
      setPending(false)
    }
  }

  return (
    <form onSubmit={decide} className="mt-4 space-y-4">
      {targets.length > 1 && <label className="grid gap-1 font-semibold">Compare with
        <select className="min-h-11 rounded-sm border border-input bg-card px-2"
          value={targetId} disabled={pending} onChange={event => { setTargetId(event.target.value); setChoice("") }}>
          <option value="">Choose a task</option>
          {targets.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
        </select>
      </label>}
      <div className="grid gap-4 text-control stack:grid-cols-2">
        {task ? <CurrentNotice task={task} /> : <p>{sourceOnly ? "Open the source notice to check the details."
          : targets.length ? "Select a task to compare." : "No matching active task in this inbox."}</p>}
        <div className="min-w-0 space-y-2">
          <h3>{sourceOnly ? "Source to check" : "Proposed change"} · {source.is_demo ? "Synthetic email" : "Gmail"}</h3>
          <GmailSourceLink source={source} />
          <p>{source.subject}</p>
          <p className="text-muted-foreground">{source.sender} · {formatDate(source.received_at)}</p>
          {source.expired ? <p>Excerpt expired</p> : !source.quotes.length ? <p>No verified quotes available.</p>
            : source.quotes.map((quote, index) => <blockquote key={index} className="rounded-sm bg-warning-soft p-3 text-warning">{quote}</blockquote>)}
        </div>
      </div>
      <fieldset disabled={pending || stale} className="grid min-w-0 gap-1 border-t pt-2">
        <legend className="pr-3 font-semibold">Your decision</legend>
        {[
          ...(task ? [["confirm", accept]] : []),
          ...(proposal.can_separate ? [["separate", "Keep as a separate task"]] : []),
          ["reject", "Reject suggestion and leave existing tasks unchanged"],
        ].map(([value, label]) => (
          <label key={value} className="flex min-h-11 cursor-pointer items-center gap-3 text-control">
            <input type="radio" className="size-4 shrink-0 accent-primary" name="decision" value={value}
              checked={choice === value} onChange={() => setChoice(value)} required />{label}
          </label>
        ))}
        {choice === "confirm" && extension && <div className="my-3 space-y-2 text-control">
          <p>Check the year before accepting. If you cannot verify it, choose Review later.</p>
          <DeadlineInputs required />
        </div>}
      </fieldset>
      {failure && <ErrorNotice message={failure} />}
      <div className="flex flex-wrap gap-2">
        {stale ? <Button type="button" onClick={() => done("Queue refreshed. Compare the latest values.")}>Refresh queue</Button>
          : <Button disabled={!choice || pending} type="submit">{pending ? "Saving…" : "Save decision"}</Button>}
        <Button variant="outline" type="button" disabled={pending}
          onClick={() => done("Left for later. No changes saved.")}>Review later</Button>
      </div>
    </form>
  )
}

export function ReviewPage() {
  const { data, error, retry } = useTaskRead(api.reviews)
  const refreshCount = useRefreshReviews()
  const [active, setActive] = useState("")
  const [result, setResult] = useState<{ message: string; taskId?: string }>()
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => { if (result) heading.current?.focus() }, [result])

  function done(message: string, taskId?: string) {
    setActive("")
    setResult({ message, taskId })
    refreshCount()
    retry()
  }

  function item(entry: Proposal | DemoTask) {
    const open = active === entry.id
    const proposal = "targets" in entry
    const source = proposal ? entry.source : entry.sources[0]
    const title = proposal ? entry.source.subject : entry.title
    const inbox = data?.inboxes.find(box => box.id === entry.account_id)
    return (
      <Card key={entry.id} className="review-item">
        <p className="text-caption font-semibold text-muted-foreground">{inbox?.email} · {source?.is_demo ? "Synthetic email" : "Gmail"}</p>
        <h3>
          <button className="flex min-h-11 w-full items-center justify-between gap-3 text-left text-item text-accent-foreground"
            aria-expanded={open} onClick={() => {
              setResult(undefined)
              setActive(open ? "" : entry.id)
            }}>
            {proposal && source?.is_demo ? title.replace(/^\[Demo\] /, "") : title}
            <ChevronDown size={18} aria-hidden className={open ? "rotate-180" : ""} />
          </button>
        </h3>
        <span className="inline-block rounded-xs bg-warning-soft px-2 py-1 text-caption font-semibold text-warning">
          {proposal ? labels[entry.reason] ?? "Unmatched notice" : "Check " + entry.review_reasons.join(", ")}
        </span>
        {open && (proposal ? <CompareNotice proposal={entry} done={done} /> : <FlaggedTask task={entry} done={done} />)}
      </Card>
    )
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1 ref={heading} tabIndex={-1}>Review queue</h1>
          <p className="mt-2 text-muted-foreground">Check the source before changing a task. Unconfirmed suggestions leave saved values in place.</p>
        </div>
        <Button asChild variant="outline"><Link to="/tasks">View all tasks</Link></Button>
      </div>
      {result && <p role="status" className="mb-4 rounded-sm bg-success-soft p-3 text-success">
        {result.message} {result.taskId && <Link className="font-semibold text-link underline underline-offset-4" to={"/tasks/" + result.taskId + "?from=reviews"}>View task</Link>}
      </p>}
      {error ? <ErrorNotice message={error} retry={retry} />
        : !data ? <Loading label="Loading review queue…" />
        : data.total === 0 ? <Card>
          <h2 className="flex items-center gap-2"><CheckCircle2 size={20} aria-hidden />Nothing to review</h2>
          <Button asChild variant="link"><Link to="/tasks">View tasks</Link></Button>
        </Card>
        : <div className="grid gap-6">
          {!!data.proposals.length && <section className="grid gap-3">
            <h2>Proposed changes · {data.proposals.length}</h2>
            {data.proposals.map(item)}
          </section>}
          {!!data.tasks.length && <section className="grid gap-3">
            <h2>Tasks needing review · {data.tasks.length}</h2>
            {data.tasks.map(item)}
          </section>}
        </div>}
    </>
  )
}
