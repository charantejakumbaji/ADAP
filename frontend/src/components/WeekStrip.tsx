import { BookOpen, BriefcaseBusiness, CalendarDays, ClipboardList, GraduationCap } from "lucide-react"
import type { DemoTask } from "@/api/client"
import "./week.css"

const icons = {
  assignment: BookOpen, exam: ClipboardList, internship: BriefcaseBusiness,
  event: CalendarDays, scholarship: GraduationCap,
}

export function TaskGlyph({ category }: { category: DemoTask["category"] }) {
  const Icon = category ? icons[category] : ClipboardList
  return <span className="task-glyph" data-category={category}><Icon size={19} aria-hidden /></span>
}

// Calendar dates stay in UTC here. Convert timestamped deadlines to Indian dates before grouping.
export function addDays(day: string, count: number) {
  const date = new Date(day)
  date.setUTCDate(date.getUTCDate() + count)
  return date.toISOString().slice(0, 10)
}

export function monday(day: string) {
  return addDays(day, -((new Date(day).getUTCDay() + 6) % 7))
}

const dayLabel = new Intl.DateTimeFormat("en-IN", { dateStyle: "full", timeZone: "UTC" })
const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

type WeekProps = {
  start: string
  selected?: string
  today?: string
  dates: string[]
  choose: (day: string) => void
}

export function WeekStrip({ start, selected, today, dates, choose }: WeekProps) {
  return (
    <div className="week-strip" role="group" aria-label="Choose a day">
      {days.map((name, i) => {
        const day = addDays(start, i)
        const count = dates.filter(date => date === day).length
        return (
          <button key={day} type="button" aria-pressed={day === selected} aria-current={day === today ? "date" : undefined}
            aria-label={dayLabel.format(new Date(day)) + ", " + count + (count === 1 ? " task" : " tasks")}
            onClick={() => choose(day)}>
            {name}<strong>{Number(day.slice(-2))}</strong>
            <span className="date-dots" aria-hidden>
              {Array.from({ length: Math.min(3, count) }, (_, n) => <i key={n} />)}
            </span>
          </button>
        )
      })}
    </div>
  )
}
