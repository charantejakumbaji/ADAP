import { useState } from "react"
import { ArrowRight, CalendarDays, ChevronLeft, ChevronRight, ClipboardCheck, Clock3, Inbox, Mail, UserRound } from "lucide-react"
import { Link } from "react-router-dom"
import { api, type DemoTask } from "@/api/client"
import { addDays, monday, TaskGlyph, WeekStrip } from "@/components/WeekStrip"
import { useReviewCount } from "@/components/AppShell"
import { ErrorNotice, Loading } from "@/components/Status"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { MailboxSummary } from "@/features/accounts/MailboxSummary"
import { useAuth } from "@/features/session/AuthProvider"
import { formatDate } from "@/features/tasks/TaskFacts"
import { SourceEvidence } from "@/features/tasks/TaskDetailPage"
import { useTaskRead } from "@/features/tasks/useTaskRead"

const loadByDeadline = (csrf: string) => api.savedTasks("sort=deadline&limit=100", csrf)
const loadRecent = (csrf: string) => api.savedTasks("sort=created&limit=5", csrf)
const india = { timeZone: "Asia/Kolkata" }
const dateKey = new Intl.DateTimeFormat("sv-SE", india)

function TaskRow({ task }: { task: DemoTask }) {
  const [expanded, setExpanded] = useState(false)
  const source = task.sources?.[0]
  const due = task.deadline_at ?? task.deadline_date
  const status = task.notice_state === "cancelled" ? "Cancelled" :
    task.progress === "completed" || task.progress === "dismissed" ? task.progress :
    task.review_reasons.length ? "Needs review" : null
  return (
    <li>
      <div className="deadline-line">
        <Link to={"/tasks/" + task.id} className="deadline-row">
          <TaskGlyph category={task.category} />
          <span className="min-w-0 grow">
            <strong className="block">{task.title}</strong>
            <span className="text-caption text-muted-foreground">
              {due ? <time dateTime={due}>Due {formatDate(due)}</time> :
                task.deadline_state === "unclear" ? "Deadline unclear" : "No deadline specified"}
            </span>
            {status && <span className={`task-flag ${status === "Needs review" ? "bg-warning-soft text-warning" : "bg-muted"}`}>{status}</span>}
          </span>
          <ChevronRight aria-hidden size={18} />
        </Link>
        {source && <button className="email-toggle" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}
          aria-label={"Source email for " + task.title}>
          <Mail size={17} aria-hidden /><span>Source</span>
        </button>}
      </div>
      {source && expanded && <div className="email-preview">
        <SourceEvidence source={source} taskId={task.id} />
      </div>}
    </li>
  )
}

function RecentTasks() {
  const { data, error, retry } = useTaskRead(loadRecent)
  if (error) return <ErrorNotice message={error} retry={retry} />
  return data ? <ul>{data.items.map(task => <TaskRow key={task.id} task={task} />)}</ul> : <Loading label="Loading recent tasks…" />
}

function taskDay(task: DemoTask) {
  return task.deadline_at ? dateKey.format(new Date(task.deadline_at)) : task.deadline_date
}

const month = new Intl.DateTimeFormat("en-IN", { month: "short", year: "numeric", timeZone: "UTC" })

function Planner({ items, total, today }: { items: DemoTask[]; total: number; today: string }) {
  const [recent, setRecent] = useState(false)
  const [selected, setSelected] = useState<string>()
  const dates = items.map(taskDay).filter((day): day is string => !!day)
  const [start, setStart] = useState(() => monday(dates.find(day => day >= today) ?? today))
  const end = addDays(start, 6)
  const shown = selected ? items.filter(task => taskDay(task) === selected) : items.slice(0, 5)
  const range = month.formatRange(new Date(start), new Date(end))

  function moveWeek(days: number) {
    setStart(days ? addDays(start, days) : monday(today))
    setSelected(days ? undefined : today)
  }

  return (
    <Card className="planner-card">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2>{total} saved {total === 1 ? "task" : "tasks"}</h2>
        <div className="sort-toggle">
          <button aria-pressed={!recent} onClick={() => setRecent(false)}>Deadline</button>
          <button aria-pressed={recent} onClick={() => setRecent(true)}>Recent</button>
        </div>
      </div>
      {recent ? <RecentTasks /> : <>
        <div className="week-nav">
          <strong>{range}</strong>
          <button onClick={() => moveWeek(0)}>Today</button>
          <button onClick={() => moveWeek(-7)} aria-label="Previous week"><ChevronLeft size={18} aria-hidden /></button>
          <button onClick={() => moveWeek(7)} aria-label="Next week"><ChevronRight size={18} aria-hidden /></button>
        </div>
        <WeekStrip start={start} selected={selected} today={today} dates={dates}
          choose={day => setSelected(day === selected ? undefined : day)} />
        <div className="deadline-caption" aria-live="polite">
          {selected ? <>
            <strong>{formatDate(selected)}</strong>
            <button onClick={() => setSelected(undefined)}>Clear date</button>
          </> : <strong>By deadline</strong>}
        </div>
        {total > items.length && <p className="text-caption text-muted-foreground">
          Calendar covers the first {items.length} tasks by deadline. View all tasks for the complete list.
        </p>}
        {shown.length ? <ul>{shown.map(task => <TaskRow key={task.id} task={task} />)}</ul> :
          <p className="py-6 text-muted-foreground">No deadlines to show for this day.</p>}
      </>}
      <Button asChild variant="link" className="mt-2">
        <Link to={recent ? "/tasks?sort=created" : "/tasks"}>View all tasks <ArrowRight size={16} aria-hidden /></Link>
      </Button>
    </Card>
  )
}

function FirstTask({ demo }: { demo: boolean }) {
  return (
    <Card className="first-task">
      <Inbox className="mb-5 text-primary" size={32} aria-hidden />
      <h2>No tasks yet</h2>
      <p className="mt-2 text-muted-foreground">
        {demo ? "Try the planner with sample assignments and opportunities." :
          "Choose a college notice to turn it into your first task."}
      </p>
      <ol className="setup-steps">
        <li>{demo ? "Add a demo inbox" : "Connect a Gmail inbox"}</li>
        <li>Choose Sync now in Connected accounts</li>
        <li>{demo ? "Open a saved task to see its source" : "Select Extract task under an imported notice"}</li>
      </ol>
      <Button asChild className="mt-6 rounded-full px-6">
        <Link to="/accounts">Open inboxes <ArrowRight size={16} aria-hidden /></Link>
      </Button>
    </Card>
  )
}

export function Dashboard() {
  const { session } = useAuth()
  const { data, error, retry } = useTaskRead(loadByDeadline)
  const reviewCount = useReviewCount()
  const now = new Date()
  const today = dateKey.format(now)
  const date = now.toLocaleDateString("en-IN", { ...india, weekday: "long", day: "numeric", month: "long", year: "numeric" })
  const next = data?.items.find(task =>
    task.progress === "open" && task.notice_state === "active" && !task.review_reasons.length &&
    (task.deadline_at ? Date.parse(task.deadline_at) >= now.getTime() : task.deadline_date && task.deadline_date >= today))
  const due = next?.deadline_at ?? next?.deadline_date

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Dashboard</h1>
          <p className="mt-2 flex items-center gap-2 text-control font-semibold">
            <CalendarDays size={17} aria-hidden />{date} · IST
          </p>
        </div>
      </div>
      <div className="workspace-layout">
        {error ? <ErrorNotice message={error} retry={retry} /> : !data ? <Loading label="Loading saved tasks…" /> :
          data.total ? <Planner items={data.items} total={data.total} today={today} /> :
          <FirstTask demo={session?.mode === "demo"} />}
        <div className="grid min-w-0 gap-4">
          {next && due && <section className="next-deadline">
            <span className="flex items-center gap-2 text-control font-semibold">
              <Clock3 size={17} aria-hidden />Upcoming deadline
            </span>
            <h2>{next.title}</h2>
            <time dateTime={due}>{formatDate(due)}</time>
            <Link to={"/tasks/" + next.id}>View task <ArrowRight size={16} aria-hidden /></Link>
          </section>}
          <Card className="review-summary">
            <h2 className="flex items-center gap-2.5"><ClipboardCheck size={21} aria-hidden />Needs review</h2>
            <p className="mt-2 text-control text-muted-foreground">
              {reviewCount === undefined ? "Check notices with uncertain fields." : reviewCount === 0
                ? "You’re caught up." : `${reviewCount} ${reviewCount === 1 ? "item needs" : "items need"} your attention.`}
            </p>
            <Button asChild variant="secondary" className="mt-4 w-full">
              <Link to="/reviews">Open review queue <ArrowRight size={16} aria-hidden /></Link>
            </Button>
          </Card>
          <MailboxSummary />
          <Link to="/profile/edit" className="flex min-h-14 items-center gap-3 rounded-lg px-4 text-control font-semibold hover:bg-accent">
            <UserRound size={18} aria-hidden />Edit student profile<ArrowRight className="ml-auto" size={16} aria-hidden />
          </Link>
        </div>
      </div>
    </>
  )
}
