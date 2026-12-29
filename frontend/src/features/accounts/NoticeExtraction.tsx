import { useState } from "react"
import { Link } from "react-router-dom"
import { api, errorMessage, type ExtractionState } from "@/api/client"
import { useRefreshReviews } from "@/components/AppShell"
import { Button } from "@/components/ui/button"
import { useAuth } from "@/features/session/AuthProvider"

type Props = {
  id: string
  subject: string
  state: ExtractionState
  onResult: (result: ExtractionState) => void
  refresh: () => void
}

export function NoticeExtraction({ id, subject, state, onResult, refresh }: Props) {
  const { authenticated } = useAuth()
  const refreshReviews = useRefreshReviews()
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState("")
  const { status, provider, tasks, pending, rejected } = state
  const hosted = provider === "groq"
  const local = provider === "ollama"
  const label = hosted ? `Groq · ${state.model}`
    : local ? `Local Ollama · ${state.model}`
    : provider === "mock" ? "Mock · Offline" : "AI unavailable"

  async function extract() {
    if (busy) return
    setBusy(true)
    setFailure("")
    try {
      const result = await authenticated(csrf => api.extractTask(id, csrf))
      onResult(result)
      if (result.status === "success") refreshReviews()
    } catch (error) {
      setFailure(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  const retry = status === "failed" || !!failure
  const action = busy ? "Extracting…" : retry ? "Retry extraction" : "Extract task"
  return (
    <div className="mt-3 grid gap-2 rounded-md bg-muted p-3 text-control" aria-live="polite">
      <p className="text-caption font-semibold text-muted-foreground">{label}</p>
      {status === "success" ? (
        <>
          {tasks.map(task => (
            <div key={task.id}>
              <Link className="font-semibold text-link underline underline-offset-4" to={`/tasks/${task.id}`}>
                {task.title}
              </Link>
              {task.needs_review && <span> · Needs review</span>}
              {task.action && <p>{task.action}</p>}
            </div>
          ))}
          {(pending > 0 || tasks.some(task => task.needs_review)) && <Link className="text-link underline underline-offset-4" to="/reviews">
            Open review queue
          </Link>}
          {rejected > 0 && <p>Dismissed suggestions ({rejected})</p>}
          {!tasks.length && !pending && !rejected && <p>No task found in this notice.</p>}
        </>
      ) : status === "running" ? (
        <div>Extraction in progress. <Button variant="link" onClick={refresh}>Check status</Button></div>
      ) : (
        <>
          {(failure || state.error) && <p role="alert">{failure || state.error}</p>}
          {status !== "unavailable" && (
            <div className="flex flex-wrap items-center gap-2">
              {hosted && <p className="min-w-0 flex-1 basis-52">
                Extracting sends this synthetic subject and notice text to Groq.
              </p>}
              {local && <p className="min-w-0 flex-1 basis-52">
                Ollama reads this subject and a short excerpt locally. The first run can take a few minutes.
              </p>}
              <Button variant="outline" disabled={busy} onClick={extract} aria-label={`${action} · ${subject}`}>
                {action}
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
