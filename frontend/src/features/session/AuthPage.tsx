import { useEffect, useState } from "react"
import { ArrowRight, ChevronRight, ClipboardCheck, FlaskConical, ShieldCheck } from "lucide-react"
import { Link, useSearchParams } from "react-router-dom"
import { api, errorMessage, type AuthConfig, type Credentials } from "@/api/client"
import notebooks from "@/assets/notebooks.svg"
import { Brand } from "@/components/Brand"
import { FormField } from "@/components/FormField"
import { ErrorNotice } from "@/components/Status"
import { ThemeControl } from "@/components/ThemeControl"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { useFormSubmit, type Validation } from "@/lib/useFormSubmit"
import { useAuth } from "./AuthProvider"

function validateCredentials(form: FormData, register: boolean): Validation<Credentials> {
  const email = String(form.get("email")).trim()
  const password = String(form.get("password"))
  const errors: Record<string, string> = {}
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) errors.email = "Enter a valid email address."
  if (!password) errors.password = "Enter your password."
  else if (register && password.length < 12) errors.password = "Use 12 to 128 characters."
  else if (password.length > 128) errors.password = "Use at most 128 characters."
  if (register && form.get("confirm") !== password) errors.confirm = "The passwords do not match."
  return { data: { email, password }, errors }
}

export function AuthPage({ register = false }: { register?: boolean }) {
  const { signIn } = useAuth()
  const [params] = useSearchParams()
  const [config, setConfig] = useState<AuthConfig>()
  const [configError, setConfigError] = useState("")
  const [demoError, setDemoError] = useState("")
  const [demoPending, setDemoPending] = useState(false)

  const { form, onSubmit, errors, failure, submitting } = useFormSubmit(
    data => validateCredentials(data, register),
    async credentials => signIn(await api.signIn(register ? "register" : "login", credentials)),
  )

  function loadOptions() {
    setConfigError("")
    api.config().then(setConfig).catch(error => setConfigError(errorMessage(error)))
  }

  useEffect(loadOptions, [])

  async function tryDemo() {
    setDemoError("")
    setDemoPending(true)
    try {
      signIn(await api.demo())
    } catch (error) {
      setDemoError(errorMessage(error))
      setDemoPending(false)
    }
  }

  const busy = submitting || demoPending

  return (
    <>
      <header className="flex min-h-15 items-center justify-between gap-2 border-b bg-card px-4 stack:min-h-17 stack:px-[clamp(24px,3.5vw,56px)]">
        <Brand />
        <ThemeControl />
      </header>
      <main id="main" className="mx-auto grid w-full max-w-[1070px] px-4 py-6 stack:py-11 desktop:grid-cols-[1.06fr_1fr] desktop:items-stretch desktop:gap-5">
        <aside className="relative isolate hidden min-h-132 flex-col justify-between overflow-hidden rounded-lg bg-hero p-8 text-hero-foreground desktop:flex">
          <div className="relative">
            <h2 className="max-w-[15ch] text-cover leading-heading">Keep college deadlines in view</h2>
            <p className="mt-4 max-w-[32ch] text-hero-muted">Find assignments, events and opportunities in the notices you receive.</p>
            <ul className="mt-6 space-y-3 text-control font-semibold">
              <li className="flex items-center gap-2"><ShieldCheck size={18} aria-hidden className="text-hero-check" />Read-only Gmail connection</li>
              <li className="flex items-center gap-2"><ClipboardCheck size={18} aria-hidden className="text-hero-check" />Source evidence for saved tasks</li>
            </ul>
          </div>
          <img src={notebooks} alt="" className="mt-3 w-[min(75%,320px)] self-end" />
        </aside>
        <Card className="mx-auto w-full max-w-[480px] stack:p-8 desktop:m-0 desktop:max-w-none">
          <h1>{register ? "Create your account" : "Welcome back"}</h1>
          <p className="mt-3 text-muted-foreground">
            {register ? "Start with your student email. Gmail access is a separate step." : "Sign in to your student workspace."}
          </p>
          <form ref={form} onSubmit={onSubmit} className="mt-5 grid gap-4" noValidate aria-busy={submitting}>
            {params.get("error") === "google" && <ErrorNotice message="Google sign-in did not finish. Try again or use your email." />}
            {failure && <ErrorNotice message={failure} />}
            <FormField label="Email address" name="email" type="email" autoComplete="username"
              placeholder="Student email address" required error={errors.email} />
            <FormField label="Password" name="password" type="password" required error={errors.password}
              autoComplete={register ? "new-password" : "current-password"}
              hint={register ? "Use 12 to 128 characters." : undefined}
              placeholder={register ? "Create a password" : "Your password"} />
            {register && (
              <FormField label="Confirm password" name="confirm" type="password" required error={errors.confirm}
                placeholder="Repeat password" autoComplete="new-password" />
            )}
            <Button type="submit" disabled={busy}>
              {register ? (submitting ? "Creating account…" : "Register") : (submitting ? "Signing in…" : "Sign in")}
              <ArrowRight size={18} aria-hidden />
            </Button>
          </form>

          <div className="mt-5 grid gap-3 border-t pt-5">
            {configError ? <ErrorNotice message={configError} retry={loadOptions} /> : !config ? (
              <p role="status" className="text-control text-muted-foreground">Checking sign-in options…</p>
            ) : (
              <>
                {config.google_enabled && !busy ? (
                  <Button asChild variant="outline"><a href={api.googleUrl}>Sign in with Google</a></Button>
                ) : (
                  <Button disabled variant="outline" aria-describedby={config.google_enabled ? undefined : "google-hint"}>
                    Sign in with Google
                  </Button>
                )}
                {!config.google_enabled && (
                  <p id="google-hint" className="text-center text-caption text-muted-foreground">
                    Google sign-in is unavailable on this server.
                  </p>
                )}
                {config.demo_enabled && (
                  <Button variant="secondary" onClick={tryDemo} disabled={busy}>
                    <FlaskConical size={18} aria-hidden />
                    {demoPending ? "Starting demo…" : "Demo login"}
                  </Button>
                )}
                {demoError && <ErrorNotice message={demoError} />}
              </>
            )}
          </div>
          <p className="mt-4 text-center text-control text-muted-foreground">
            {register ? "Already registered?" : "New to ADAP AI?"}{" "}
            <Button asChild variant="link">
              <Link to={register ? "/login" : "/register"}>
                {register ? "Sign in" : "Create an account"} <ChevronRight size={16} aria-hidden />
              </Link>
            </Button>
          </p>
        </Card>
      </main>
    </>
  )
}
