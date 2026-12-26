import { FlaskConical } from "lucide-react"
import { Link } from "react-router-dom"

export function Brand() {
  return (
    <Link to="/" aria-label="ADAP AI home" className="inline-flex items-center text-[1.25rem] font-bold tracking-heading">
      <img src="/adap.svg" width={34} height={34} alt="" className="mr-2.5" />
      ADAP <span className="ml-1.5 text-primary">AI</span>
    </Link>
  )
}

export function DemoBanner() {
  return (
    <div className="inline-flex flex-wrap items-center gap-1.5 rounded-sm bg-accent px-2 py-1.5 text-xs text-accent-foreground stack:gap-2 stack:px-3 stack:text-caption">
      <FlaskConical size={16} aria-hidden />
      <strong>Demo mode</strong>
      <span className="sr-only border-l border-primary/40 pl-1.5 font-medium min-[400px]:not-sr-only stack:pl-2">Synthetic emails</span>
    </div>
  )
}
