import { FlaskConical } from "lucide-react"
import { Link } from "react-router-dom"

export function Brand() {
  return (
    <Link to="/" aria-label="ADAP AI home" className="brand">
      <img src="/adap.svg" width={40} height={40} alt="" />
      ADAP <span>AI</span>
    </Link>
  )
}

export function DemoBanner() {
  return (
    <div className="demo-label inline-flex flex-wrap items-center gap-1.5 rounded-sm bg-accent px-2 py-1.5 text-xs text-accent-foreground stack:gap-2 stack:px-3 stack:text-caption">
      <FlaskConical size={16} aria-hidden />
      <strong>Demo mode</strong>
      <span className="font-medium min-[520px]:border-l min-[520px]:border-primary/40 min-[520px]:pl-2">Synthetic emails</span>
    </div>
  )
}
