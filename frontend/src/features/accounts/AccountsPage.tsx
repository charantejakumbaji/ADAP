import { useEffect, useRef, useState } from "react"
import { FlaskConical, Inbox, Info, LockKeyhole, Plus, ShieldCheck, UsersRound } from "lucide-react"
import { useSearchParams } from "react-router-dom"
import { api, errorMessage, type ConnectedAccount } from "@/api/client"
import { ErrorNotice, Loading } from "@/components/Status"
import { Alert } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { useAuth } from "@/features/session/AuthProvider"
import { AccountCard, type Removal } from "./AccountCard"
import { useAccounts } from "./useAccounts"

type Selection = { account: ConnectedAccount; title: string; kind: Removal; trigger: HTMLElement | null }
type Notice = { tone: "success" | "warning"; text: string }

function callbackNotice(result: string | null): string {
  switch (result) {
    case "duplicate": return "This Gmail inbox is already connected. Choose another inbox or use its existing account card."
    case "wrong_mailbox": return "Google returned a different inbox. Choose the Google account you originally connected."
    case "expired": return "The Gmail connection request expired. Start it again from this page."
    case "failed": return "Gmail authorization did not finish. You can try again from this page."
    default: return ""
  }
}

function PermissionPanel({ demo }: { demo: boolean }) {
  return (
    <aside aria-label="Gmail connection information" className="grid min-w-0 gap-4">
      <Card>
        <h2>What Gmail allows</h2>
        <ul className="mt-4 grid gap-4">
          <li className="flex gap-3">
            <span className="grid size-10 shrink-0 place-content-center rounded-md bg-success-soft text-success">
              <ShieldCheck size={21} aria-hidden />
            </span>
            <div>
              <h3 className="text-control">Read-only access</h3>
              <p className="mt-1 text-control text-muted-foreground">ADAP AI can read messages for sync. Sending, modifying and deleting Gmail messages are disabled.</p>
            </div>
          </li>
          <li className="flex gap-3">
            <span className="grid size-10 shrink-0 place-content-center rounded-md bg-accent text-accent-foreground">
              <LockKeyhole size={20} aria-hidden />
            </span>
            <div>
              <h3 className="text-control">Minimal storage</h3>
              <p className="mt-1 text-control text-muted-foreground">ADAP AI keeps message details and short excerpts.</p>
            </div>
          </li>
          <li className="flex gap-3">
            <span className="grid size-10 shrink-0 place-content-center rounded-md bg-info-soft text-info">
              <UsersRound size={20} aria-hidden />
            </span>
            <div>
              <h3 className="text-control">Your choice</h3>
              <p className="mt-1 text-control text-muted-foreground">You can disconnect each inbox or delete its imported data. Email content is never used to train shared models.</p>
            </div>
          </li>
        </ul>
      </Card>
      <Alert variant="info">
        {demo ? <FlaskConical aria-hidden size={19} /> : <Info aria-hidden size={19} />}
        <div>
          <strong>{demo ? "Demo mode" : "Multiple inboxes"}</strong>
          <p className="mt-1">
            {demo ? "Demo inboxes use synthetic emails. Sign out of the demo and sign in to your student account to connect Gmail."
              : "Each inbox has its own permission, sync history and disconnect controls."}
          </p>
        </div>
      </Alert>
    </aside>
  )
}

function ConfirmRemoval({ selection, busy, failure, dismiss, confirm }: {
  selection: Selection
  busy: boolean
  failure: string
  dismiss: () => void
  confirm: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const cancel = useRef<HTMLButtonElement>(null)
  const deleting = selection.kind === "delete"

  useEffect(() => {
    const element = dialog.current
    if (!element) return
    element.showModal()
    cancel.current?.focus()
    return () => { if (element.open) element.close() }
  }, [])

  return (
    <dialog
      ref={dialog}
      aria-labelledby="removal-title"
      aria-describedby="removal-description"
      className="m-auto max-h-[90dvh] w-[min(440px,90vw)] overflow-y-auto rounded-lg border bg-card p-6 text-card-foreground shadow-dialog backdrop:bg-hero/45"
      onCancel={event => { event.preventDefault(); if (!busy) dismiss() }}
    >
      <h2 id="removal-title">{deleting ? "Delete imported data?" : "Disconnect inbox?"}</h2>
      <p className="my-3 text-muted-foreground">{selection.title} · {selection.account.email}</p>
      <div id="removal-description" className="space-y-3 text-muted-foreground">
        <p>
          {deleting ? "This permanently removes the connection and its imported emails and sync history."
            : "New syncs stop and saved credentials are removed. You can keep or delete the imported data separately."}
        </p>
        {deleting && <p>Your student profile and original inbox messages stay intact.</p>}
      </div>
      {failure && <div className="mt-4"><ErrorNotice message={failure} /></div>}
      <div className="mt-5 flex flex-wrap justify-end gap-2.5">
        <Button ref={cancel} type="button" variant="outline" onClick={dismiss} disabled={busy}>Cancel</Button>
        <Button
          type="button"
          className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
          onClick={confirm}
          disabled={busy}
        >
          {deleting ? busy ? "Deleting…" : "Delete imported data" : busy ? "Disconnecting…" : "Disconnect"}
        </Button>
      </div>
    </dialog>
  )
}

export function AccountsPage() {
  const { session, authenticated } = useAuth()
  const { data, failure, refresh, rememberRun, forgetAccount } = useAccounts()
  const [params, setParams] = useSearchParams()
  const [pending, setPending] = useState(false)
  const [actionError, setActionError] = useState("")
  const [notice, setNotice] = useState<Notice | null>(null)
  const [selection, setSelection] = useState<Selection | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const demo = session?.mode === "demo"
  const canAdd = demo || data?.gmail_enabled
  const callback = params.get("gmail")
  const callbackError = callbackNotice(callback)
  const inboxes = data?.accounts ?? []
  const addressCounts = new Map<string, number>()
  for (const account of inboxes) {
    if (!account.is_demo) addressCounts.set(account.email, (addressCounts.get(account.email) ?? 0) + 1)
  }

  async function perform(action: () => Promise<void>) {
    setPending(true)
    setActionError("")
    setNotice(null)
    if (callback) setParams({}, { replace: true })
    try {
      await action()
      refresh()
    } catch (error) {
      setActionError(errorMessage(error))
    } finally {
      setPending(false)
    }
  }

  function authorize(account?: ConnectedAccount) {
    return perform(async () => {
      const result = await authenticated(csrf => api.authorizeGmail(csrf, account?.id))
      if (!demo) {
        const destination = new URL(result.authorization_url ?? "", window.location.origin)
        if (destination.origin !== "https://accounts.google.com" || destination.pathname !== "/o/oauth2/v2/auth") {
          throw new Error("Invalid Gmail authorization destination")
        }
        window.location.assign(destination.href)
        return
      }
      setNotice({ tone: "success", text: account ? "Synthetic inbox reconnected." : "Synthetic inbox added." })
    })
  }

  function dismiss(removed = false) {
    const trigger = selection?.trigger
    setSelection(null)
    setActionError("")
    window.requestAnimationFrame(() => {
      if (!removed && trigger?.isConnected) trigger.focus()
      else heading.current?.focus()
    })
  }

  function remove() {
    if (!selection) return
    const { kind, account } = selection
    return perform(async () => {
      const result = await authenticated(csrf =>
        kind === "delete" ? api.deleteAccount(account.id, csrf) : api.disconnectAccount(account.id, csrf),
      )
      if (kind === "delete") forgetAccount(account.id)
      const completed = kind === "delete" ? "Imported data deleted." : "Inbox disconnected. Imported data remains available."
      setNotice(result.revocation === "failed" ? {
        tone: "warning",
        text: `${completed} Google could not confirm revocation. Remove ADAP AI’s access in your Google Account under third-party connections.`,
      } : { tone: "success", text: completed })
      // Disconnect may remove its action button as well.
      dismiss(true)
    })
  }

  const addButton = (
    <Button type="button" onClick={() => authorize()} disabled={pending || !canAdd}>
      <Plus size={18} aria-hidden />{demo ? "Add demo inbox" : "Connect Gmail"}
    </Button>
  )

  return (
    <>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 ref={heading} tabIndex={-1}>Connected accounts</h1>
          <p className="mt-1.5 text-muted-foreground">Manage inbox access, sync history and stored data.</p>
        </div>
        {Boolean(data?.accounts.length) && addButton}
      </div>

      <div className="workspace-layout">
        <div className="grid min-w-0 gap-4">
          {callbackError && <ErrorNotice message={callbackError} />}
          {callback === "connected" && <Alert variant="success">Gmail connected. Start a sync to import recent messages.</Alert>}
          {!selection && actionError && <ErrorNotice message={actionError} />}
          {notice && <Alert variant={notice.tone}>{notice.text}</Alert>}
          {failure && <ErrorNotice message={failure} retry={refresh} />}

          {!data && !failure && <Card><Loading label="Loading connected accounts…" /></Card>}
          {data && !canAdd && (
            <Alert variant="info"><Info size={19} aria-hidden />Gmail connection is unavailable until the server OAuth client is configured.</Alert>
          )}
          {data && data.accounts.length === 0 && (
            <Card>
              <span className="grid size-10 place-content-center rounded-md bg-accent text-accent-foreground">
                <Inbox size={20} aria-hidden />
              </span>
              <h2 className="mt-3">No inboxes connected</h2>
              <p className="mt-2 text-muted-foreground">
                {demo ? "Add a synthetic inbox to try an email sync with sample student messages."
                  : "Connect an inbox to sync recent messages with read-only access."}
              </p>
              <div className="mt-4">{addButton}</div>
            </Card>
          )}

          {data && inboxes.map((account, index) => {
            const duplicateAddress = (addressCounts.get(account.email) ?? 0) > 1
            const title = account.is_demo ? "Synthetic inbox" : duplicateAddress ? `Gmail inbox ${index + 1}` : "Gmail inbox"
            return (
              <AccountCard
                key={account.id}
                account={account}
                title={title}
                busy={pending}
                gmailEnabled={data.gmail_enabled}
                sync={() => perform(async () => {
                  const run = await authenticated(csrf => api.syncAccount(account.id, csrf))
                  rememberRun(run)
                })}
                reconnect={() => authorize(account)}
                remove={kind => {
                  const active = document.activeElement
                  setSelection({ account, title, kind, trigger: active instanceof HTMLElement ? active : null })
                  setActionError("")
                }}
              />
            )
          })}
        </div>
        <PermissionPanel demo={demo} />
      </div>

      {selection && (
        <ConfirmRemoval selection={selection} busy={pending} failure={actionError} dismiss={() => dismiss()} confirm={remove} />
      )}
    </>
  )
}
