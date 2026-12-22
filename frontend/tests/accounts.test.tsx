import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router-dom"
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest"
import { App } from "@/App"
import type { AccountList, ConnectedAccount, Session, SyncRun } from "@/api/client"

const session: Session = {
  id: "student-1", email: "student@example.test", mode: "real",
  profile_complete: true, csrf_token: "test-csrf",
}
const syncedAt = "2027-01-11T03:15:00Z"
const run: SyncRun = {
  id: "run-1", account_id: "account-1", is_demo: false, status: "succeeded", mode: "initial",
  created_at: syncedAt, started_at: syncedAt, finished_at: syncedAt,
  available_at: syncedAt, retry_attempt: 0,
  seen_count: 23, imported_count: 20, duplicate_count: 2, failed_count: 0,
  truncated: false, error_code: null,
}
const account: ConnectedAccount = {
  id: "account-1", email: "inbox@example.test", provider: "gmail", status: "active",
  is_demo: false, last_synced_at: syncedAt, coverage_start: "2027-01-06T10:00:00Z",
  coverage_end: syncedAt, history: [run], message_count: 20,
}
const empty = { gmail_enabled: true, accounts: [] } satisfies AccountList
const accounts = (...items: ConnectedAccount[]) => Response.json({ gmail_enabled: true, accounts: items })
const unavailable = () => Response.json({ error: { code: "SERVICE_UNAVAILABLE", message: "Accounts are temporarily unavailable." } }, { status: 503 })

function open(handler: (route: string, options: RequestInit) => Response | Promise<Response> | undefined, options?: {
  mode?: Session["mode"]
  route?: string
}) {
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    const route = new URL(url, "http://localhost").pathname.replace(/^.*\/api\/v1/, "")
    if (route === "/me") return Response.json({ ...session, mode: options?.mode ?? "real" })
    return await handler(route, init) ?? unavailable()
  })
  vi.stubGlobal("fetch", fetch)
  render(<MemoryRouter initialEntries={[options?.route ?? "/accounts"]}><App /></MemoryRouter>)
  return fetch
}

// jsdom's dialog element lacks the native modal methods in some versions.
const nativeModal = HTMLDialogElement.prototype.showModal
const nativeClose = HTMLDialogElement.prototype.close
beforeAll(() => {
  if (!nativeModal) HTMLDialogElement.prototype.showModal = function () { this.open = true }
  if (!nativeClose) HTMLDialogElement.prototype.close = function () { this.open = false }
})
afterAll(() => {
  if (!nativeModal) Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal")
  if (!nativeClose) Reflect.deleteProperty(HTMLDialogElement.prototype, "close")
})

describe("connected accounts", () => {
  it("shows progress before offering the first Gmail connection", async () => {
    let finish!: (response: Response) => void
    const response = new Promise<Response>(resolve => { finish = resolve })
    open(path => path === "/accounts" ? response : undefined)
    expect(await screen.findByText("Loading connected accounts…")).toBeVisible()
    await act(async () => finish(Response.json(empty)))
    expect(await screen.findByRole("heading", { name: "No inboxes connected" })).toBeVisible()
    expect(screen.getByRole("button", { name: "Connect Gmail" })).toBeEnabled()
  })

  it("explains missing live credentials and lets the student retry an unavailable list", async () => {
    let tries = 0
    open(path => path === "/accounts" && ++tries > 1 ? Response.json({ ...empty, gmail_enabled: false }) : undefined)
    const user = userEvent.setup()
    expect(await screen.findByRole("alert")).toHaveTextContent("Accounts are temporarily unavailable")
    await user.click(screen.getByRole("button", { name: "Try again" }))
    expect(await screen.findByRole("button", { name: "Connect Gmail" })).toBeDisabled()
    expect(screen.getByText(/unavailable until the server OAuth client is configured/)).toBeVisible()
  })

  it("adds a demo inbox without live OAuth and shows its imported notices as synthetic text", async () => {
    let connected = false
    const fetch = open((route, init) => {
      if (route === "/accounts") {
        return Response.json({
          gmail_enabled: false,
          accounts: connected ? [{ ...account, is_demo: true, email: "synthetic@example.test" }] : [],
        })
      }
      if (route === "/accounts/gmail/authorize" && init.method === "POST") {
        connected = true
        return Response.json({ authorization_url: null })
      }
      if (route === "/accounts/account-1/communications") {
        return Response.json({ items: [{
          id: "synthetic-1", sender: "Notice desk", subject: "Coding workshop",
          snippet: "<img src=x>", received_at: syncedAt, is_demo: true,
        }] })
      }
    }, { mode: "demo" })
    const user = userEvent.setup()
    await user.click(await screen.findByRole("button", { name: "Add demo inbox" }))
    expect(await screen.findByRole("heading", { name: "Synthetic inbox" })).toBeVisible()
    expect(screen.getAllByText("Demo mode").length).toBeGreaterThan(0)
    await user.click(screen.getByText("View synthetic emails (20)"))
    expect(await screen.findByRole("heading", { name: "Coding workshop" })).toBeVisible()
    expect(screen.getByText("Synthetic email")).toBeVisible()
    expect(screen.getByText("<img src=x>")).toBeVisible()
    expect(screen.queryByText("Open in Gmail")).toBeNull()
    const authorize = fetch.mock.calls.find(([url]) => url.endsWith("/gmail/authorize"))
    expect(new Headers(authorize?.[1].headers).get("X-CSRF-Token")).toBe(session.csrf_token)
    expect(authorize?.[1].body).toBe("{}")
  })

  it("sends just the notice ID on demand and links the saved task after a retry", async () => {
    let finish!: (response: Response) => void
    const first = new Promise<Response>(resolve => { finish = resolve })
    let calls = 0
    const state = { provider: "groq", model: "test-model", tasks: [], pending: 0, rejected: 0 }
    const fetch = open(route => {
      if (route === "/accounts") return accounts({ ...account, is_demo: true })
      if (route.endsWith("/communications")) return Response.json({ items: [{
        id: "notice", subject: "Quiz", snippet: "Complete by Monday.", sender: "Office",
        received_at: syncedAt, is_demo: true, extraction: { ...state, status: "ready" },
      }] })
      if (route === "/communications/notice/extract") {
        if (++calls === 1) return first
        return Response.json({ ...state, status: "success", tasks: [
          { id: "task1", title: "Database quiz", action: "Complete", needs_review: true },
        ] })
      }
      if (route === "/reviews/count") return Response.json({ total: 1 })
    }, { mode: "demo" })
    const user = userEvent.setup()
    await user.click(await screen.findByText("View synthetic emails (20)"))
    expect(await screen.findByText(/sends this synthetic subject and notice text to Groq/)).toBeVisible()
    expect(calls).toBe(0)
    await user.click(screen.getByRole("button", { name: /Extract task/ }))
    expect(screen.getByRole("button", { name: /Extracting/ })).toBeDisabled()
    const post = fetch.mock.calls.find(([url]) => url.endsWith("/notice/extract"))![1]
    expect(post.method).toBe("POST")
    expect(post.body).toBeUndefined()
    expect(new Headers(post.headers).get("X-CSRF-Token")).toBe(session.csrf_token)
    await act(async () => finish(Response.json({ ...state, status: "failed", error: "Groq timed out" })))
    expect(await screen.findByText("Groq timed out")).toBeVisible()
    await user.click(screen.getByRole("button", { name: /Retry extraction/ }))
    expect(await screen.findByRole("link", { name: "Database quiz" })).toHaveAttribute("href", "/tasks/task1")
    expect(screen.getByText(/· Needs review/)).toBeVisible()
    expect(calls).toBe(2)
  })

  it("shows a previous empty result without invoking the provider", async () => {
    open(route => {
      if (route === "/accounts") return accounts({ ...account, is_demo: true })
      if (route.endsWith("/communications")) return Response.json({ items: [{
        id: "notice", subject: "Seminar", snippet: "", sender: "Office", received_at: syncedAt, is_demo: true,
        extraction: { status: "success", provider: "mock", tasks: [], pending: 0, rejected: 0 },
      }] })
    }, { mode: "demo" })
    await userEvent.click(await screen.findByText("View synthetic emails (20)"))
    expect(await screen.findByText("No task found in this notice.")).toBeVisible()
    expect(screen.getByText("Mock · Offline")).toBeVisible()
    expect(screen.queryByRole("button", { name: /Extract task/ })).toBeNull()
  })

  it("opens the owned Gmail source through the backend without following email text", async () => {
    open(route => {
      if (route === "/accounts") return accounts(account)
      if (route.endsWith("/communications")) return Response.json({ items: [{
        id: "source-1", subject: "https://untrusted.invalid", snippet: "", sender: "Office",
        received_at: syncedAt, is_demo: false,
      }] })
    })
    await userEvent.click(await screen.findByText("View imported emails (20)"))
    const link = await screen.findByRole("link", { name: /Open in Gmail/ })
    expect(screen.queryByRole("button", { name: /Extract task/ })).toBeNull()
    expect(link.getAttribute("href")).toMatch(/\/api\/v1\/communications\/source-1\/gmail$/)
    expect(link).toHaveAttribute("target", "_blank")
    expect(link).toHaveAttribute("rel", "noopener noreferrer")
  })

  it("extracts selected Gmail mail locally and opens Tasks and Review in a regular session", async () => {
    const state = { provider: "ollama", model: "qwen3:4b", tasks: [], pending: 0, rejected: 0 }
    const source = { id: "notice", subject: "Database quiz", received_at: syncedAt, is_demo: false,
      provider: state.provider, model: state.model, reason: "CREATED" }
    const task = {
      id: "quiz", title: "Database quiz", action: "Complete", account_id: account.id, version: 1,
      kind: "event", category: "exam", progress: "open", notice_state: "active",
      deadline_at: null, deadline_date: null, deadline_state: "unclear", eligibility_text: null,
      review_reasons: ["deadline"], review_details: { deadline: "Confirm the date and year." },
      protected_fields: [], sources: [source],
    }
    const inboxes = [{ id: account.id, email: account.email }]
    const fetch = open((route, init) => {
      if (route === "/accounts") return accounts(account)
      if (route.endsWith("/communications")) return Response.json({ items: [{
        ...source, sender: "College office", snippet: "Complete by Monday.",
        extraction: { ...state, status: "ready" },
      }] })
      if (route === "/communications/notice/extract" && init.method === "POST") {
        return Response.json({ ...state, status: "success", tasks: [
          { id: task.id, title: task.title, action: task.action, needs_review: true },
        ] })
      }
      if (route === "/reviews/count") return Response.json({ total: 1 })
      if (route === "/reviews") return Response.json({ tasks: [task], proposals: [], inboxes, total: 1 })
      if (route === "/tasks") return Response.json({ items: [task], inboxes, total: 1, offset: 0, limit: 10 })
      return undefined
    })
    const user = userEvent.setup()
    await user.click(await screen.findByText("View imported emails (20)"))
    expect(await screen.findByText("Local Ollama · qwen3:4b")).toBeVisible()
    expect(fetch.mock.calls.some(([url]) => url.endsWith("/extract"))).toBe(false)
    await user.click(screen.getByRole("button", { name: /Extract task/ }))
    expect(await screen.findByRole("link", { name: task.title })).toHaveAttribute("href", "/tasks/quiz")
    await user.click(screen.getByRole("link", { name: "Open review queue" }))
    expect(await screen.findByText(/Tasks needing review/)).toBeVisible()
    expect(screen.getByText(account.email + " · Gmail")).toBeVisible()
    await user.click(screen.getAllByRole("link", { name: "Tasks" })[0])
    expect(await screen.findByText(/Confirm the date and year/)).toBeVisible()
    expect(screen.getByRole("link", { name: /Open in Gmail/ })).toHaveAttribute("href",
      expect.stringMatching(/\/api\/v1\/communications\/notice\/gmail$/))
  })

  it("shows queued sync progress and refreshes the history after the job finishes", async () => {
    const queued: SyncRun = {
      ...run, status: "queued", started_at: null, finished_at: null, seen_count: 0, imported_count: 0,
    }
    let requested = false
    let statusReads = 0
    open((route, init) => {
      if (route === "/accounts/account-1/sync" && init.method === "POST") {
        requested = true
        return Response.json(queued)
      }
      if (route === "/accounts") return accounts({
        ...account,
        last_synced_at: requested && statusReads > 0 ? syncedAt : null,
        history: requested ? [statusReads++ === 0 ? queued : run] : [],
      })
    })
    const user = userEvent.setup()
    await user.click(await screen.findByRole("button", { name: "Sync now" }))
    expect(await screen.findByRole("button", { name: "Sync in progress" })).toBeDisabled()
    expect(await screen.findByText("Complete", {}, { timeout: 3000 })).toBeVisible()
    expect(screen.getByText("23 checked · 20 new · 2 already imported")).toBeVisible()
  })

  it("shows expired access and partial imports on their own mailbox cards", async () => {
    open(route => route === "/accounts" ? accounts(
      { ...account, status: "needs_reconnect" },
      {
        ...account, id: "second", email: "another@example.test", status: "error",
        history: [{ ...run, id: "partial", account_id: "second", status: "partial", failed_count: 1, truncated: true }],
      },
    ) : undefined, { route: "/accounts?gmail=wrong_mailbox" })
    expect(await screen.findByRole("button", { name: "Reconnect Gmail" })).toBeEnabled()
    expect(screen.getByRole("button", { name: "Retry sync" })).toBeEnabled()
    expect(screen.getByText(/authorization expired or was revoked/)).toBeVisible()
    expect(screen.getByText(/Only part of this inbox was checked/)).toBeVisible()
    expect(screen.getByText("Sync reached the message limit.")).toBeVisible()
    expect(screen.getByText(/Google returned a different inbox/)).toBeVisible()
  })

  it("distinguishes live mailboxes with identical masked addresses in cards and confirmations", async () => {
    const masked = "s•••@gmail.com"
    open(route => route === "/accounts" ? accounts(
      { ...account, email: masked },
      { ...account, id: "account-2", email: masked, history: [] },
    ) : undefined)
    const user = userEvent.setup()
    expect(await screen.findByRole("region", { name: "Gmail inbox 1" })).toBeVisible()
    const second = screen.getByRole("region", { name: "Gmail inbox 2" })
    await user.click(within(second).getByRole("button", { name: "Disconnect" }))
    expect(within(screen.getByRole("dialog")).getByText(`Gmail inbox 2 · ${masked}`)).toBeVisible()
  })

  it("requires confirmation, restores focus on cancel and keeps deletion separate from disconnect", async () => {
    let state: "connected" | "disconnected" | "deleted" = "connected"
    const fetch = open((route, init) => {
      if (route === "/accounts") return state === "deleted" ? accounts() : accounts({
        ...account, status: state === "connected" ? "active" : "disconnected",
      })
      if (route === "/accounts/account-1/disconnect" && init.method === "POST") {
        state = "disconnected"
        return Response.json({ revocation: "failed" })
      }
      if (route === "/accounts/account-1" && init.method === "DELETE") {
        state = "deleted"
        return Response.json({ revocation: "not_required" })
      }
    })
    const user = userEvent.setup()
    const disconnect = await screen.findByRole("button", { name: "Disconnect" })
    await user.click(disconnect)
    let dialog = screen.getByRole("dialog", { name: "Disconnect inbox?" })
    expect(within(dialog).getByRole("button", { name: "Cancel" })).toHaveFocus()
    fireEvent(dialog, new Event("cancel", { cancelable: true }))
    await waitFor(() => expect(disconnect).toHaveFocus())
    expect(fetch.mock.calls.some(([url]) => url.endsWith("/disconnect"))).toBe(false)

    await user.click(disconnect)
    dialog = screen.getByRole("dialog", { name: "Disconnect inbox?" })
    await user.click(within(dialog).getByRole("button", { name: "Disconnect" }))
    expect(await screen.findByText(/Google could not confirm revocation/)).toBeVisible()
    expect(await screen.findByText("20 emails stored")).toBeVisible()
    expect(await screen.findByText("Disconnected")).toBeVisible()

    await user.click(screen.getByRole("button", { name: "Delete imported data" }))
    dialog = screen.getByRole("dialog", { name: "Delete imported data?" })
    await user.click(within(dialog).getByRole("button", { name: "Delete imported data" }))
    expect(await screen.findByText("Imported data deleted.")).toBeVisible()
    expect(await screen.findByRole("heading", { name: "No inboxes connected" })).toBeVisible()
    const deletion = fetch.mock.calls.find(([, init]) => init.method === "DELETE")
    expect(new Headers(deletion?.[1].headers).get("X-CSRF-Token")).toBe(session.csrf_token)
  })

  it("shows the inbox sync summary on the dashboard", async () => {
    open(route => route === "/accounts" ? accounts(account) : undefined, { route: "/dashboard" })
    expect(await screen.findByText("1 Gmail inbox connected")).toBeVisible()
    expect(screen.getByRole("link", { name: "Manage connected accounts" })).toHaveAttribute("href", "/accounts")
  })
})
