import { ExternalLink } from "lucide-react"
import { api } from "@/api/client"
import { useAuth } from "@/features/session/AuthProvider"
import { Button } from "@/components/ui/button"

// Only the backend knows the Gmail message ID. Demo sessions never leave ADAP AI.
export function GmailSourceLink({ source }: { source: { id: string; is_demo: boolean } }) {
  const { session } = useAuth()
  if (session?.mode !== "real" || source.is_demo !== false) return null
  return (
    <Button asChild variant="link">
      <a href={api.gmailUrl(source.id)} target="_blank" rel="noopener noreferrer">
        Open in Gmail <ExternalLink aria-hidden size={15} />
        <span className="sr-only">in a new tab</span>
      </a>
    </Button>
  )
}
