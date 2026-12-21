import { CircleAlert, LoaderCircle } from "lucide-react"
import { Alert } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"

export function Loading({ label }: { label: string }) {
  return (
    <div role="status" className="mx-auto max-w-lg space-y-4 py-12 text-muted-foreground">
      <p className="flex items-center gap-2"><LoaderCircle size={19} className="animate-spin" />{label}</p>
      <div aria-hidden className="animate-pulse space-y-3">
        <div className="h-7 w-1/2 rounded-sm bg-muted" />
        <div className="h-12 rounded-sm bg-muted" />
      </div>
    </div>
  )
}

export function ErrorNotice({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <Alert variant="destructive">
      <CircleAlert aria-hidden size={19} />
      <div>
        <p>{message}</p>
        {retry && <Button variant="link" type="button" onClick={retry}>Try again</Button>}
      </div>
    </Alert>
  )
}
