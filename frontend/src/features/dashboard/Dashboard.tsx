import { ArrowRight, CalendarDays, ClipboardCheck, ClipboardList, Inbox, UserRound } from "lucide-react"
import { Link } from "react-router-dom"
import { api } from "@/api/client"
import notebooks from "@/assets/notebooks.svg"
import { useReviewCount } from "@/components/AppShell"
import { ErrorNotice, Loading } from "@/components/Status"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { MailboxSummary } from "@/features/accounts/MailboxSummary"
import { useAuth } from "@/features/session/AuthProvider"
import { formatDate } from "@/features/tasks/TaskFacts"
import { useTaskRead } from "@/features/tasks/useTaskRead"

const loadRecentTasks = (csrf: string) => api.savedTasks("sort=created&limit=4", csrf)

export function Dashboard() {
  const { session } = useAuth()
  const { data, error, retry } = useTaskRead(loadRecentTasks)
  const reviewCount = useReviewCount()
  const demo = session?.mode === "demo"
  const date = new Intl.DateTimeFormat("en-IN", {
    weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata",
  }).format(new Date())

  return (
    <>
      <div className="page-header">
        <h1>Dashboard</h1>
        <p className="flex items-center gap-2 rounded-md border bg-card px-3 py-2 text-control text-muted-foreground">
          <CalendarDays size={16} aria-hidden />{date} · IST
        </p>
      </div>
      <div className="workspace-layout">
        <div className="grid min-w-0 gap-4">
          <section className="relative isolate overflow-hidden rounded-lg bg-hero px-5 py-6 text-hero-foreground [--ring:var(--hero-foreground)] stack:p-7">
            <img src={notebooks} alt="" className="pointer-events-none absolute -right-3 -bottom-5 -z-10 hidden w-[40%] max-w-56 min-[460px]:block stack:right-2" />
            <div className="min-[460px]:max-w-[62%]">
              <span className="grid size-9 place-items-center rounded-xs bg-white/10 text-hero-highlight">
                <ClipboardList size={19} aria-hidden />
              </span>
              <h2 className="mt-4 text-2xl leading-heading stack:text-3xl">
                {data ? data.total ? `${data.total} saved ${data.total === 1 ? "task" : "tasks"}` : "No tasks yet" : "Your tasks"}
              </h2>
              <p className="mt-2 max-w-[34ch] text-control text-hero-muted">
                {!data ? "Find your deadlines and their source notices here."
                  : data.total ? "Open a task to check its deadline, evidence and revision history."
                  : demo ? "Sync a synthetic inbox to try tasks and review a sample notice."
                  : "Sync a Gmail inbox and select a notice to extract your first task."}
              </p>
              <Button asChild className="mt-5 bg-white text-hero hover:bg-hero-muted">
                <Link to={data?.total === 0 ? "/accounts" : "/tasks"}>
                  {data?.total === 0 ? "Open inboxes" : "View tasks"} <ArrowRight size={16} aria-hidden />
                </Link>
              </Button>
            </div>
          </section>

          <Card className="stack:p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2>Recently saved</h2>
              {!!data?.items.length && <Link className="inline-flex min-h-11 items-center gap-1.5 text-control font-semibold text-accent-foreground hover:underline"
                to="/tasks?sort=created">View all <ArrowRight size={15} aria-hidden /></Link>}
            </div>
            {error ? <ErrorNotice message={error} retry={retry} /> : !data ? (
              <Loading label="Loading saved tasks…" />
            ) : data.items.length === 0 ? (
              <p className="flex items-center gap-3 rounded-md bg-muted p-3 text-control text-muted-foreground">
                <Inbox size={20} aria-hidden />Tasks will appear here after you save them.
              </p>
            ) : (
              <ul className="divide-y">
                {data.items.map(task => {
                  const due = task.deadline_at ?? task.deadline_date
                  const status = task.notice_state === "cancelled" ? "Cancelled" : task.review_reasons.length ? "Needs review" : null
                  return (
                    <li key={task.id}>
                      <Link to={`/tasks/${task.id}`} className="flex min-h-16 items-start gap-3 rounded-xs px-1 py-3 hover:bg-muted">
                        <span className="grid size-9 shrink-0 place-content-center rounded-xs bg-accent text-accent-foreground">
                          <ClipboardList size={17} aria-hidden />
                        </span>
                        <span className="min-w-0 grow">
                          <span className="block font-semibold">{task.title}</span>
                          <span className="block text-caption text-muted-foreground">
                            {due ? <>Due <time dateTime={due}>{formatDate(due)}</time></> : task.deadline_state === "unclear"
                              ? "Deadline unclear" : "No deadline specified"}
                          </span>
                          {status && <span className="mt-1 inline-block rounded-xs bg-warning-soft px-2 py-0.5 text-caption font-semibold text-warning">{status}</span>}
                        </span>
                        <ArrowRight size={16} className="mt-1.5 text-muted-foreground" aria-hidden />
                      </Link>
                    </li>
                  )
                })}
              </ul>
            )}
          </Card>
        </div>

        <div className="grid min-w-0 gap-4">
          <Card className="stack:p-5">
            <span className="mb-3 grid size-9 place-items-center rounded-xs bg-warning-soft text-warning">
              <ClipboardCheck size={19} aria-hidden />
            </span>
            <h2>Needs review</h2>
            <p className="mt-2 text-control text-muted-foreground">
              {reviewCount === undefined ? "Check notices with uncertain fields." : reviewCount === 0
                ? "You’re caught up." : `${reviewCount} ${reviewCount === 1 ? "item needs" : "items need"} your attention.`}
            </p>
            <Button asChild variant="link" className="mt-1">
              <Link to="/reviews">Open review queue <ArrowRight size={16} aria-hidden /></Link>
            </Button>
          </Card>
          <MailboxSummary />
          <Link to="/profile/edit" className="flex min-h-16 items-center gap-3 rounded-lg border bg-card p-4 transition-colors hover:bg-muted">
            <span className="grid size-9 shrink-0 place-items-center rounded-xs bg-accent text-accent-foreground">
              <UserRound size={18} aria-hidden />
            </span>
            <span className="grow font-semibold">Edit student profile</span>
            <ArrowRight size={16} aria-hidden />
          </Link>
        </div>
      </div>
    </>
  )
}
