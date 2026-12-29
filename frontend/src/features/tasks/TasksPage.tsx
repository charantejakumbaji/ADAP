import { useCallback, useEffect, useState } from "react"
import { Mail, Search, SlidersHorizontal } from "lucide-react"
import { TaskGlyph } from "@/components/WeekStrip"
import { Link, useSearchParams } from "react-router-dom"
import { api, type DemoTask, type TaskPage } from "@/api/client"
import { ErrorNotice, Loading } from "@/components/Status"
import { GmailSourceLink } from "@/components/GmailSourceLink"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { useAuth } from "@/features/session/AuthProvider"
import { formatDate, TaskFacts, TaskStatus } from "./TaskFacts"
import { useTaskRead } from "./useTaskRead"

function TaskCard({ task, search, inbox }: { task: DemoTask; search: string; inbox?: string }) {
  const path = "/tasks/" + task.id + search
  const source = task.sources[0]
  return (
    <Card className="task-card flex flex-col stack:p-5">
      <div className="flex min-w-0 items-start gap-3">
        <TaskGlyph category={task.category} />
        <div className="min-w-0">
          <h2><Link className="hover:text-accent-foreground hover:underline" to={path}>{task.title}</Link></h2>
          <div className="mt-2"><TaskStatus task={task} /></div>
        </div>
      </div>
      <div className="grow py-2"><TaskFacts task={task} compact /></div>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-x-4 border-t pt-1 text-caption text-muted-foreground">
        {source ? <Button asChild variant="link">
          <Link to={path + "#source-" + source.id}><Mail size={16} aria-hidden />Source email · {formatDate(source.received_at)}</Link>
        </Button> : <span>Source unavailable</span>}
        {source && <GmailSourceLink source={source} />}
        <span>{inbox && `${inbox} · `}Version {task.version}</span>
      </div>
    </Card>
  )
}

const categories = ["assignment", "exam", "internship", "event", "scholarship"]
const progress = ["open", "completed", "dismissed"]
const filterKeys = ["account_id", "category", "progress", "needs_review", "sort"]
const options = (values: string[]) => values.map(value => [value, value[0].toUpperCase() + value.slice(1)])

export function TasksPage() {
  const { session } = useAuth()
  const demo = session?.mode === "demo"
  const [params, setParams] = useSearchParams()
  const query = params.toString()
  const load = useCallback((csrf: string) => api.savedTasks(query, csrf), [query])
  const { data, error, retry } = useTaskRead(load)
  const [inboxes, setInboxes] = useState<TaskPage["inboxes"]>([])
  useEffect(() => { if (data) setInboxes(data.inboxes) }, [data])

  function change(name: string, value: string) {
    const next = new URLSearchParams(params)
    next.delete("offset")
    if (value) next.set(name, value)
    else next.delete(name)
    setParams(next)
  }

  function filter(name: string, label: string, all: string, choices: string[][]) {
    return (
      <label className="grid min-w-0 gap-1 text-control font-semibold">
        {label}
        <select name={name} className="min-h-11 w-full min-w-0 rounded-sm border border-input bg-card px-2 font-normal"
          value={params.get(name) ?? ""} onChange={event => change(name, event.target.value)}>
          <option value="">{all}</option>
          {choices.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
        </select>
      </label>
    )
  }

  const filtered = ["q", "account_id", "category", "progress", "needs_review", "offset"].some(name => params.has(name))
  const filterCount = filterKeys.filter(name => params.has(name)).length
  const [filtersOpen, setFiltersOpen] = useState(filterCount > 0)
  const category = params.get("category")
  useEffect(() => { if (category) setFiltersOpen(true) }, [category])
  return (
    <>
      <div className="page-header">
        <div>
          <h1>Tasks</h1>
          <p className="mt-2 text-muted-foreground">
            Saved from your {demo ? "synthetic" : "Gmail"} inboxes. Open a task to check its source and history.
          </p>
        </div>
        <Button asChild variant="outline"><Link to="/reviews">Open review queue</Link></Button>
      </div>
      <Card className="mb-5">
        <form role="search" className="task-search flex flex-wrap items-end gap-3" onSubmit={event => {
          event.preventDefault()
          change("q", String(new FormData(event.currentTarget).get("q")).trim())
        }}>
          <label className="grid grow basis-56 gap-1 text-control font-semibold">
            Search saved tasks
            <Input key={params.get("q") ?? ""} type="search" name="q" placeholder="Search by title or action"
              maxLength={100} defaultValue={params.get("q") ?? ""} />
          </label>
          <Button type="submit"><Search size={16} aria-hidden />Search</Button>
          <Button variant="outline" type="button" aria-expanded={filtersOpen} aria-controls="task-filters"
            onClick={() => setFiltersOpen(!filtersOpen)}>
            <SlidersHorizontal size={16} aria-hidden />Filters{filterCount ? " (" + filterCount + ")" : ""}
          </Button>
          <Button type="reset" variant="secondary" onClick={() => setParams({})}>Clear filters</Button>
        </form>
        <div id="task-filters" hidden={!filtersOpen} className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-[1fr_1.6fr_1fr_1fr_1fr]">
          {filter("category", "Category", "All categories", options(categories))}
          {filter("account_id", "Inbox", "All inboxes", inboxes.map(item => [item.id, item.email]))}
          {filter("progress", "Progress", "All progress", options(progress))}
          {filter("needs_review", "Review", "All tasks", [["true", "Needs review"], ["false", "No review flags"]])}
          {filter("sort", "Sort by", "Deadline first", [["created", "Newest first"]])}
        </div>
      </Card>
      {error ? <ErrorNotice message={error} retry={retry} />
        : !data ? <Loading label="Loading saved tasks…" />
        : !data.items.length ? (
          <Card>
            <h2>{filtered ? "No matches" : demo ? "No demo tasks yet" : "No saved tasks yet"}</h2>
            {filtered ? <Button variant="link" onClick={() => setParams({})}>Show all tasks</Button> : (
              <>
                <p className="mt-2">{demo ? "Add a demo inbox or select Sync now on an existing one."
                  : "Open Connected accounts, expand an imported inbox and choose Extract task on a notice."}</p>
                <Button asChild className="mt-4"><Link to="/accounts">Open connected accounts</Link></Button>
              </>
            )}
          </Card>
        ) : (
          <section aria-label="Saved tasks" className="grid gap-4">
            <p role="status" className="text-control font-semibold text-muted-foreground">
              {data.total === 1 ? "1 task" : `Showing ${data.offset + 1}–${data.offset + data.items.length} of ${data.total} tasks`}
            </p>
            <div className="grid grid-cols-1 gap-4 min-[1160px]:grid-cols-2">
              {data.items.map(task => <TaskCard key={task.id} task={task} search={query ? "?" + query : ""}
                inbox={data.inboxes.find(item => item.id === task.account_id)?.email} />)}
            </div>
            {data.total > data.limit && <nav className="flex justify-between" aria-label="Task pages">
              <Button variant="outline" disabled={!data.offset}
                onClick={() => change("offset", data.offset > data.limit ? String(data.offset - data.limit) : "")}>Previous</Button>
              <Button variant="outline" disabled={data.offset + data.limit >= data.total}
                onClick={() => change("offset", String(data.offset + data.limit))}>Next</Button>
            </nav>}
          </section>
        )}
    </>
  )
}
