import { ArrowRight, ChevronRight, FlaskConical } from "lucide-react"
import { Link, useSearchParams } from "react-router-dom"
import { api, type Credentials } from "@/api/client"
import { Brand } from "@/components/Brand"
import { FormField } from "@/components/FormField"
import { ErrorNotice } from "@/components/Status"
import { ThemeControl } from "@/components/ThemeControl"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { useFormSubmit, type Validation } from "@/lib/useFormSubmit"
import { useAuth } from "./AuthProvider"
import { useSignInOptions } from "./useSignInOptions"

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
  const { config, configError, loadOptions, tryDemo, demoError, demoPending } = useSignInOptions()

  const { form, onSubmit, errors, failure, submitting } = useFormSubmit(
    data => validateCredentials(data, register),
    async credentials => signIn(await api.signIn(register ? "register" : "login", credentials)),
  )

  const busy = submitting || demoPending

  return (
    <div className="auth-view">
      <div className="campus" aria-hidden="true" />
      <header className="site-nav">
        <Brand />
        <ThemeControl />
      </header>
      <main id="main" className="grid place-items-center px-4 py-7">
        <Card className="mx-auto w-full max-w-[460px] stack:p-8">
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
    </div>
  )
}
