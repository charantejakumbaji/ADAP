import { useEffect, useState } from "react"
import { FlaskConical, Info } from "lucide-react"
import { api, ApiError, errorMessage, type Profile, type ProfileFields } from "@/api/client"
import { ErrorNotice, Loading } from "@/components/Status"
import { Alert } from "@/components/ui/alert"
import { Card } from "@/components/ui/card"
import { useAuth } from "@/features/session/AuthProvider"
import { ProfileForm } from "./ProfileForm"

export function ProfilePage({ setup = false }: { setup?: boolean }) {
  const { session, authenticated, setProfileComplete } = useAuth()
  const [profile, setProfile] = useState<Profile | null>()
  const [failure, setFailure] = useState("")
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let current = true
    authenticated(api.profile)
      .then(data => { if (current) setProfile(data) })
      .catch(error => {
        if (!current) return
        if (error instanceof ApiError && error.status === 404) setProfile(null)
        else setFailure(errorMessage(error))
      })
    return () => { current = false }
  }, [attempt])

  async function save(fields: ProfileFields) {
    const updated = await authenticated(csrf => api.saveProfile(fields, csrf, Boolean(profile)))
    setProfile(updated)
    setProfileComplete(updated.profile_complete)
  }

  return (
    <>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1>{setup ? "Set up your profile" : "Student profile"}</h1>
          <p className="mt-1.5 text-muted-foreground">Used to explain which notices apply to you.</p>
        </div>
        {session?.mode === "demo" && (
          <span className="inline-flex items-center gap-1.5 rounded-xs bg-accent px-2.5 py-1 text-badge font-semibold text-accent-foreground">
            <FlaskConical aria-hidden size={15} />Synthetic profile
          </span>
        )}
      </div>
      {failure ? (
        <ErrorNotice message={failure} retry={() => { setFailure(""); setAttempt(attempt + 1) }} />
      ) : profile === undefined ? (
        <Loading label="Loading your academic details…" />
      ) : (
        <div className="workspace-layout">
          <ProfileForm profile={profile} setup={setup} save={save} />
          <aside className="grid gap-5">
            {profile?.active_backlogs === null && (
              <Alert variant="warning">
                <Info size={20} aria-hidden />
                <div>
                  <strong>Active backlogs unknown</strong>
                  <p className="mt-1">If a notice requires zero active backlogs, eligibility will stay unknown until you provide a count.</p>
                </div>
              </Alert>
            )}
            <Card>
              <h2>Why this matters</h2>
              <p className="mt-3 text-muted-foreground">
                Academic details help match the rules in a notice. A missing fact never counts as a failed requirement.
              </p>
              <p className="mt-4 border-t pt-4 text-muted-foreground">
                Skills and interests help explain relevance. They cannot replace an eligibility requirement.
              </p>
            </Card>
          </aside>
        </div>
      )}
    </>
  )
}
