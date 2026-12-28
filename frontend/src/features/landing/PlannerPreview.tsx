import { useRef, useState } from "react"
import { ArrowRight, CalendarDays, Check, ChevronRight, Mail, Sparkles } from "lucide-react"
import { TaskGlyph, WeekStrip } from "@/components/WeekStrip"

const sample = [
  { day: "15", category: "event", task: "Register for robotics lab", sender: "Robotics Club", time: "4 PM", subject: "Lab registration", text: "Reserve a spot for the robotics lab by" },
  { day: "16", category: "exam", task: "Algorithms quiz", sender: "Prof. Rao", time: "10 AM", subject: "Algorithms · Quiz 2", text: "The algorithms quiz begins in room 204 on" },
  { day: "17", category: "internship", task: "Apply for design internship", sender: "Placement Cell", time: "6 PM", subject: "Design internship applications", text: "Submit your portfolio and internship application by" },
  { day: "18", category: "assignment", task: "Submit database project", sender: "Prof. Meera Rao", time: "5 PM", subject: "Database Systems · Final project", text: "Please upload your final project report to the course portal by" },
  { day: "18", category: "internship", task: "Internship application", sender: "Placement Cell", time: "7 PM", subject: "Summer internship · Applications", text: "Complete the summer internship form and attach your résumé by" },
  { day: "18", category: "exam", task: "Operating Systems quiz", sender: "Prof. Arjun Das", time: "8 PM", subject: "Online quiz · Operating Systems", text: "The online quiz on process scheduling opens on" },
  { day: "19", category: "event", task: "Attend careers workshop", sender: "Careers Office", time: "2 PM", subject: "Careers workshop", text: "Join us in the auditorium for a workshop on" },
  { day: "19", category: "assignment", task: "Upload lab notes", sender: "Prof. Khan", time: "9 PM", subject: "Lab notes upload", text: "Please submit your signed lab notes by" },
  { day: "20", category: "scholarship", task: "Apply for scholarship", sender: "Student Affairs", time: "5 PM", subject: "Scholarship deadline", text: "Submit your scholarship application by" },
] as const

export function PlannerPreview() {
  const [date, setDate] = useState("2027-03-18")
  const [index, setIndex] = useState(0)
  const [extracted, setExtracted] = useState(false)
  const source = useRef<HTMLDivElement>(null)
  const tasks = sample.filter(row => date.endsWith(row.day))
  const current = tasks[index]

  function select(day: string, row: number) {
    setDate(day)
    setIndex(row)
    setExtracted(false)
  }

  return (
    <section className="planner-frame" id="planner" aria-label="Interactive sample planner">
      <div className="planner">
        <div className="preview-week">
          <div className="preview-head">
            <h2>This week</h2>
            <span><CalendarDays size={16} aria-hidden />15–21 March 2027</span>
          </div>
          <WeekStrip start="2027-03-15" selected={date} dates={sample.map(item => "2027-03-" + item.day)}
            choose={day => select(day, 0)} />
          <div className="sample-list">
            {tasks.map((item, i) => (
              <button key={item.task} aria-pressed={index === i} aria-controls="sample-source" onClick={() => {
                select(date, i)
                requestAnimationFrame(() => {
                  const panel = source.current
                  if (panel && panel.getBoundingClientRect().bottom > window.innerHeight) {
                    panel.scrollIntoView({ block: "nearest" })
                  }
                })
              }}>
                <TaskGlyph category={item.category} />
                <strong>{item.task}</strong>
                <span>{item.time}</span><ChevronRight size={16} aria-hidden />
              </button>
            ))}
            {!current && <p>No tasks on Sunday. Choose another day to see its notices.</p>}
          </div>
        </div>
        <div ref={source} id="sample-source" className="preview-source" aria-live="polite">
          <div className="preview-head">
            <h3><Mail size={17} aria-hidden />Source email</h3><span className="sample-label">Sample</span>
          </div>
          {current ? <div key={current.task} className="preview-message">
            {extracted ? <>
              <h4>{current.task}</h4>
              <div className="sample-result">
                <Check size={18} aria-hidden /> Due {current.day} March · {current.time} IST
              </div>
            </> : <>
            <div className="sender">
              <span aria-hidden>{current.sender.split(" ").slice(-2).map(word => word[0]).join("")}</span>
              <div><strong>{current.sender}</strong><small>To me</small></div>
            </div>
            <h4>{current.subject}</h4>
            <p>{current.text} <mark>{current.day} March at {current.time} IST</mark>.</p>
            </>}
            <button className="source-action" onClick={() => setExtracted(!extracted)}>
              {extracted ? <>View source <ArrowRight size={16} aria-hidden /></> :
                <><Sparkles size={16} aria-hidden /> Extract task</>}
            </button>
          </div> : <button className="source-action" onClick={() => select("2027-03-18", 0)}>Back to Thursday <ArrowRight size={16} aria-hidden /></button>}
        </div>
      </div>
    </section>
  )
}
