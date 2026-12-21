import { CheckCircle2, ChevronRight, Inbox } from "lucide-react"
import { Link } from "react-router-dom"
import notebooks from "@/assets/notebooks.svg"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { MailboxSummary } from "@/features/accounts/MailboxSummary"
import { useAuth } from "@/features/session/AuthProvider"

export function Dashboard() {
  const { session } = useAuth()
  const demo = session?.mode === "demo"
  const date = new Intl.DateTimeFormat("en-IN", {
    weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata",
  }).format(new Date())

  return (
    <>
      <div className="mb-6">
        <h1>Dashboard</h1>
        <p className="mt-1.5 text-muted-foreground">{date} · IST</p>
      </div>
      <div className="workspace-layout">
        <section className="relative flex min-h-60 items-center overflow-hidden rounded-lg bg-hero p-5 text-hero-foreground stack:p-7">
          <div className="w-3/5">
            <p className="flex items-center gap-2 text-eyebrow font-bold tracking-eyebrow text-hero-highlight uppercase">
              <Inbox size={16} aria-hidden />Up next
            </p>
            <h2 className="my-3 text-2xl leading-heading stack:text-3xl">No tasks yet</h2>
            <p className="text-control text-hero-muted stack:text-body">
              {demo ? "Try importing student notices with a synthetic inbox."
                : "Your profile is ready. Tasks, deadlines and opportunities will appear here."}
            </p>
          </div>
          <img src={notebooks} alt="" className="absolute right-[2%] w-[37%] max-w-64" />
        </section>
        <div className="grid min-w-0 gap-4">
          <MailboxSummary />
          <Card>
            <h2>Student profile</h2>
            <p className="mt-4 flex items-center gap-2 text-control font-semibold text-success">
              <CheckCircle2 size={18} aria-hidden />Required details complete
            </p>
            <p className="mt-2 text-muted-foreground">Keep your academic details and interests up to date.</p>
            <div className="mt-5 border-t pt-3">
              <Button asChild variant="link">
                <Link to="/profile/edit">Edit profile <ChevronRight size={16} aria-hidden /></Link>
              </Button>
            </div>
          </Card>
        </div>
      </div>
    </>
  )
}
