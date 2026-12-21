import { useState } from "react"
import { CheckCircle2 } from "lucide-react"
import { Link } from "react-router-dom"
import type { Profile, ProfileFields } from "@/api/client"
import { FormField } from "@/components/FormField"
import { ErrorNotice } from "@/components/Status"
import { Alert } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { useFormSubmit } from "@/lib/useFormSubmit"
import { validateProfile } from "./validateProfile"

type ProfileFormProps = {
  profile: Profile | null
  setup: boolean
  save: (fields: ProfileFields) => Promise<void>
}

export function ProfileForm({ profile, setup, save }: ProfileFormProps) {
  const [saved, setSaved] = useState(false)
  const { form, onSubmit, errors, failure, submitting } = useFormSubmit(validateProfile, async fields => {
    await save(fields)
    setSaved(true)
  })

  return (
    <Card>
      <form ref={form} noValidate onSubmit={onSubmit} onInput={() => setSaved(false)} aria-busy={submitting}>
        <h2>Academic details</h2>
        <p className="mt-2 text-control text-muted-foreground">
          College, department and year of study are required. Leave other details blank if unsure.
        </p>
        {failure && <div className="mt-4"><ErrorNotice message={failure} /></div>}
        <fieldset disabled={submitting} className="mt-5 grid min-w-0 gap-4 stack:grid-cols-2">
          <legend className="sr-only">Academic details</legend>
          <FormField label="College" name="college" defaultValue={profile?.college}
            autoComplete="organization" required error={errors.college} />
          <FormField label="Department" name="department" defaultValue={profile?.department}
            placeholder="e.g. IT or CSE" required error={errors.department} />
          <FormField label="Year of study" name="academic_year" defaultValue={profile?.academic_year}
            inputMode="numeric" required placeholder="1–6" error={errors.academic_year} />
          <FormField label="Graduation year" name="graduation_year" defaultValue={profile?.graduation_year ?? ""}
            inputMode="numeric" placeholder="YYYY" error={errors.graduation_year} />
          <FormField label="CGPA out of 10" name="cgpa" defaultValue={profile?.cgpa ?? ""}
            inputMode="decimal" placeholder="0–10" error={errors.cgpa} />
          <FormField label="Active backlogs" name="active_backlogs" defaultValue={profile?.active_backlogs ?? ""}
            inputMode="numeric" placeholder="Unknown" hint="Enter 0 only if you have none." error={errors.active_backlogs} />
        </fieldset>
        <div className="my-5 border-t" />
        <h2>Skills and interests</h2>
        <p className="mt-2 text-control text-muted-foreground">Separate items with commas. Add up to 20 in each list.</p>
        <fieldset disabled={submitting} className="mt-5 grid min-w-0 gap-4 stack:grid-cols-2">
          <legend className="sr-only">Skills, interests and career goals</legend>
          <FormField label="Skills" name="skills" defaultValue={profile?.skills.join(", ")}
            placeholder="e.g. Java, Python" error={errors.skills} />
          <FormField label="Interests" name="interests" defaultValue={profile?.interests.join(", ")}
            placeholder="e.g. Research, software" error={errors.interests} />
          <div className="stack:col-span-2">
            <FormField label="Career goals" name="career_goals" multiline defaultValue={profile?.career_goals}
              hint="Up to 500 characters." error={errors.career_goals} />
          </div>
        </fieldset>
        <div className="mt-5 flex flex-wrap gap-3 border-t pt-5">
          <Button type="submit" disabled={submitting}>
            {submitting ? "Saving…" : setup ? "Save and continue" : "Save changes"}
          </Button>
          {!setup && !submitting && (
            <Button asChild variant="outline"><Link to="/dashboard">Back to dashboard</Link></Button>
          )}
        </div>
        {saved && !submitting && !failure && (
          <Alert variant="success" className="mt-4"><CheckCircle2 size={18} aria-hidden />Profile saved.</Alert>
        )}
      </form>
    </Card>
  )
}
