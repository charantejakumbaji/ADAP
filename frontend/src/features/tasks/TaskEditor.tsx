import { useState, type FormEvent } from "react"
import { api, ApiError, errorMessage, type Correction, type DemoTask } from "@/api/client"
import { ErrorNotice } from "@/components/Status"
import { Button } from "@/components/ui/button"
import { Input, Textarea } from "@/components/ui/input"
import { useAuth } from "@/features/session/AuthProvider"
import { TaskFacts } from "./TaskFacts"

function timing(task: DemoTask) {
  if (!task.deadline_at) return { day: task.deadline_date ?? "", clock: "" }
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(new Date(task.deadline_at))
  const part = (name: string) => parts.find(item => item.type === name)?.value
  return { day: [part("year"), part("month"), part("day")].join("-"), clock: part("hour") + ":" + part("minute") }
}

export function DeadlineInputs({ day = "", clock = "", required = false }: {
  day?: string; clock?: string; required?: boolean
}) {
  const [date, setDate] = useState(day)
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="grid min-w-0 gap-1">
        {required ? "Verified new deadline" : "Deadline"}
        <Input type="date" name="day" value={date} required={required} max="9999-12-31"
          onChange={event => setDate(event.target.value)} />
      </label>
      <label className="grid min-w-0 gap-1">
        Time in IST (optional)
        <Input type="time" name="clock" defaultValue={clock} disabled={!date} />
      </label>
    </div>
  )
}

type EditorProps = {
  task: DemoTask
  onCancel: () => void
  onSaved: (updated: DemoTask) => void
}

export function TaskEditor({ task, onCancel, onSaved }: EditorProps) {
  const { authenticated } = useAuth()
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState("")
  const [latest, setLatest] = useState<DemoTask>()
  const original = timing(task)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return
    const form = new FormData(event.currentTarget)
    const field = (name: string) => String(form.get(name) ?? "").trim()
    const day = field("day")
    const clock = field("clock")
    // Keep untouched fields out of the PATCH, including after a version conflict.
    const changes: Correction = { expected_version: latest?.version ?? task.version }
    if (field("title") !== task.title) changes.title = field("title")
    if (field("category") !== task.category) changes.category = field("category") as Correction["category"]
    if (field("action") !== (task.action ?? "")) changes.action = field("action") || null
    if (field("eligibility") !== (task.eligibility_text ?? "")) changes.eligibility = field("eligibility") || null
    if (day !== original.day || clock !== original.clock) changes.deadline = day ? { day, clock: clock || undefined } : null
    if (!field("title")) return setError("Enter a title.")
    if (Object.keys(changes).length === 1) return setError("Change at least one field before saving.")
    setSaving(true)
    setError("")
    try {
      const updated = await authenticated(csrf => api.correctTask(task.id, changes, csrf))
      onSaved(updated)
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 409) {
        try {
          setLatest(await authenticated(csrf => api.task(task.id, csrf)))
          setError("This task changed. Compare the saved version below before applying your changes.")
        } catch (reloadError) {
          setError(errorMessage(reloadError))
        }
      } else setError(errorMessage(failure))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="mt-4 grid gap-4 border-t pt-4 text-control" onSubmit={submit}>
      <h3>Edit task · Version {task.version}</h3>
      <p className="text-muted-foreground">Change only facts you can verify. Clearing an action, deadline or eligibility puts it back in review.</p>
      <fieldset disabled={saving} className="grid min-w-0 gap-3 font-semibold">
        <label className="grid gap-1">Title
          <Input name="title" required autoFocus maxLength={500} defaultValue={task.title} />
        </label>
        <label className="grid gap-1">Category
          <select className="min-h-11 rounded-sm border border-input bg-card px-3 font-normal"
            name="category" defaultValue={task.category ?? ""} required>
            <option value="" disabled>Choose category</option>
            {["assignment", "exam", "internship", "event", "scholarship"].map(value => (
              <option key={value} value={value}>{value[0].toUpperCase() + value.slice(1)}</option>
            ))}
          </select>
        </label>
        <label className="grid gap-1">Required action
          <Input name="action" maxLength={500} defaultValue={task.action ?? ""} />
        </label>
        <DeadlineInputs {...original} />
        <label className="grid gap-1">Eligibility criteria
          <Textarea name="eligibility" maxLength={500} defaultValue={task.eligibility_text ?? ""} />
        </label>
      </fieldset>
      {error && <ErrorNotice message={error} />}
      {latest && <div className="rounded-sm bg-background p-3">
        <h3>Latest saved version · {latest.version}</h3>
        <p>{latest.title} · {latest.category}</p>
        <TaskFacts task={latest} />
      </div>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={saving}>{saving ? "Saving…" : latest ? "Apply changes to latest version" : "Save correction"}</Button>
        <Button type="button" disabled={saving} variant="outline" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  )
}
