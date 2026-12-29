import { useEffect, useRef, useState } from "react"
import { ArrowDown, ArrowRight, ChevronDown, Mail, Menu, Play, X } from "lucide-react"
import { Link } from "react-router-dom"
import { Brand } from "@/components/Brand"
import { ThemeControl } from "@/components/ThemeControl"
import { ErrorNotice } from "@/components/Status"
import { useSignInOptions } from "@/features/session/useSignInOptions"
import { PlannerPreview } from "./PlannerPreview"
import illustration from "@/assets/paper-flight.webp"
import "./landing.css"

const steps = [
  { title: "Connect your inbox", text: "Link your college Gmail with read-only access, or try a demo inbox with sample notices." },
  { title: "Choose a notice", text: "Select an imported email to extract the action and deadline. Anything unclear goes to your review queue." },
  { title: "Check the details", text: "Compare a deadline with the original wording. Correct the task or leave it for later." },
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
        <a href="#how-it-works">How it works</a>
        <a href="#planner">Sample planner</a>
        <a href="#faq">FAQ</a>
      </nav>
      <div className="nav-actions">
        <ThemeControl withSettings />
        <Link to="/login" className="sign-in">Sign in</Link>
        <Link to="/register" className="site-button primary-cta">Get started</Link>
        <button ref={trigger} id="menu-trigger" aria-label={menu ? "Close menu" : "Open menu"} aria-expanded={menu}
          aria-controls="public-nav" onClick={() => setMenu(!menu)}>{menu ? <X /> : <Menu />}</button>
      </div>
    </header>
  )
}

export function LandingPage() {
  const { config, tryDemo, demoPending, demoError } = useSignInOptions()
  return (
    <div className="landing">
      <Header />
      <main id="main">
        <section className="intro">
          <div className="intro-copy">
            <h1>Your inbox, <span>in order.</span></h1>
            <p>Turn college emails into tasks and deadlines.</p>
            <div className="start-panel">
              {config?.demo_enabled ?
                <button type="button" className="site-button demo-cta" disabled={demoPending} onClick={tryDemo}>
                  <Play size={17} aria-hidden />{demoPending ? "Starting…" : "Try demo"}
                </button> :
                <a className="site-button demo-cta" href="#how-it-works">See how <ArrowDown size={16} aria-hidden /></a>}
              <div className="or-rule">or</div>
              <Link className="site-button primary-cta" to="/register"><Mail size={18} aria-hidden />Continue with email</Link>
              {demoError && <ErrorNotice message={demoError} />}
              <p>Already have an account? <Link to="/login">Sign in</Link></p>
            </div>
          </div>
          <img className="flight" src={illustration} alt="" width="1254" height="1254" fetchPriority="high" />
        </section>
        <section id="how-it-works" className="steps">
          <h2>How it works</h2>
          <ol>
            {steps.map(({ title, text }) => (
              <li key={title}><h3>{title}</h3><p>{text}</p></li>
            ))}
          </ol>
        </section>
        <div className="sample-section" id="planner">
          <h2>Try the planner</h2>
          <p>Choose a day and a task to see the email it came from.</p>
          <PlannerPreview />
        </div>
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
      <footer><Brand /><Link to="/register" className="site-button primary-cta">Get started <ArrowRight size={16} aria-hidden /></Link></footer>
    </div>
  )
}
