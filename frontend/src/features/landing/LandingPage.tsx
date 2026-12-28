import { useEffect, useRef, useState } from "react"
import { ArrowRight, ArrowUpRight, ChevronDown, Mail, Menu, Play, ScanText, ShieldCheck, X } from "lucide-react"
import { Link } from "react-router-dom"
import { Brand } from "@/components/Brand"
import { ThemeControl } from "@/components/ThemeControl"
import { ErrorNotice } from "@/components/Status"
import { useSignInOptions } from "@/features/session/useSignInOptions"
import { PlannerPreview } from "./PlannerPreview"
import "./landing.css"

const steps = [
  { Icon: Mail, title: "Connect your inbox", text: "Link your college Gmail with read-only access, or try a demo inbox with sample notices." },
  { Icon: ScanText, title: "Choose a notice", text: "Select an imported email to extract the action and deadline. Anything unclear goes to your review queue." },
  { Icon: ShieldCheck, title: "Check the details", text: "Compare a deadline with the original wording. Correct the task or leave it for later." },
]

const questions = [
  ["Can ADAP AI change my emails?", "Gmail access is read-only. ADAP AI can import notices and keep short excerpts. It can’t send, edit or delete your Gmail messages."],
  ["Which emails are processed by AI?", "You choose a synced notice and select Extract task. When local extraction is enabled, the local model reads its subject and a short excerpt. Syncing alone doesn’t send Gmail messages to AI."],
  ["What happens if a deadline changes?", "The review queue lets you compare a proposed update with the original task. You decide whether to accept the change."],
  ["Can I disconnect an inbox?", "Yes. In Connected accounts, disconnect to stop syncing or choose Delete imported data to remove that inbox and its saved records."],
]

function Header() {
  const [menu, setMenu] = useState(false)
  const navigation = useRef<HTMLElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (menu) navigation.current?.querySelector("a")?.focus()
  }, [menu])

  return (
    <header className="site-nav" onKeyDown={event => {
      if (event.key === "Escape" && menu) {
        setMenu(false)
        trigger.current?.focus()
      }
    }} onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) setMenu(false)
    }}>
      <Brand />
      <nav ref={navigation} aria-label="Main" id="public-nav" className={menu ? "expanded" : ""} onClick={() => setMenu(false)}>
        <a href="#planner">Planner</a>
        <a href="#how-it-works">How it works</a>
        <a href="#faq">FAQ</a>
      </nav>
      <div className="nav-actions">
        <ThemeControl compact />
        <Link to="/login" className="sign-in">Sign in <ArrowUpRight size={16} aria-hidden /></Link>
        <button ref={trigger} id="menu-trigger" aria-label={menu ? "Close menu" : "Open menu"} aria-expanded={menu}
          aria-controls="public-nav" onClick={() => setMenu(!menu)}>{menu ? <X /> : <Menu />}</button>
      </div>
    </header>
  )
}

function Flight() {
  return (
    <svg viewBox="0 0 270 150" className="flight" aria-hidden="true">
      <path d="M-6 133C44 154 155 90 111 74S92 167 215 49" stroke="currentColor" fill="none" strokeDasharray="5 6" strokeWidth="1.6" />
      <g className="paper-plane" transform="translate(203 5) rotate(-10 28 25)">
        <path d="m0 16 59-14-30 47-9-18z" fill="#fcfbef" stroke="#365d62" strokeWidth="1.4" strokeLinejoin="round"/>
        <path d="M59 2 15 26l-2 15 9-10z" fill="#659698" stroke="#365d62" strokeWidth="1.4" strokeLinejoin="round"/>
        <path d="m13 41 7-11 4 6z" fill="#254b53"/>
      </g>
    </svg>
  )
}

export function LandingPage() {
  const { config, tryDemo, demoPending, demoError } = useSignInOptions()
  return (
    <div className="landing">
      <div className="campus" aria-hidden="true" />
      <Header />
      <main id="main">
        <section className="intro">
          <Flight />
          <h1>Your semester, <em>in focus.</em></h1>
          <p>ADAP AI turns college emails into a clear plan for assignments, exams, and opportunities.</p>
          <div className="hero-actions">
            <Link className="pill primary-cta" to="/register">Get started <ArrowRight size={18} aria-hidden /></Link>
            {config?.demo_enabled ?
              <button type="button" className="pill demo-cta" disabled={demoPending} onClick={tryDemo}>
                <Play size={16} fill="currentColor" aria-hidden />{demoPending ? "Starting…" : "Try demo"}
              </button> :
              <a className="pill demo-cta" href="#how-it-works">See how <ChevronDown size={16} aria-hidden /></a>}
          </div>
          {demoError && <ErrorNotice message={demoError} />}
        </section>
        <PlannerPreview />
        <section id="how-it-works" className="steps">
          <h2>How it works</h2>
          <ol>
            {steps.map(({ Icon, title, text }) => (
              <li key={title}><Icon aria-hidden size={26} /><h3>{title}</h3><p>{text}</p></li>
            ))}
          </ol>
        </section>
        <section id="faq" className="faq">
          <h2>Common questions</h2>
          <div>{questions.map(([question, answer]) => (
            <details key={question}>
              <summary>{question}<ChevronDown size={20} aria-hidden /></summary>
              <p>{answer}</p>
            </details>
          ))}</div>
        </section>
      </main>
      <footer><Brand /><Link to="/register" className="pill primary-cta">Get started <ArrowRight size={16} aria-hidden /></Link></footer>
    </div>
  )
}
