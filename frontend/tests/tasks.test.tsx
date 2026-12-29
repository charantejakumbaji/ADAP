import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"
import { App } from "@/App"
import type { DemoTask, Revision, TaskPage } from "@/api/client"

const when = "2027-01-08T20:00:00Z"
const notice = {
  id: "original", subject: "Engineering scholarship", received_at: when, is_demo: true,
  reason: "CREATED", provider: "mock", model: "synthetic-fixtures",
}
const task: DemoTask = {
  id: "task-1", account_id: "inbox-1", kind: "opportunity", version: 2, created_at: when,
  title: "Engineering scholarship", category: "scholarship", progress: "open", notice_state: "active",
  action: "Apply", deadline_date: "2027-02-12", deadline_at: null, deadline_state: "date_only",
  eligibility_text: null, review_reasons: ["eligibility"], review_details: { eligibility: "Confirm the eligibility criteria" },
  protected_fields: ["deadline"], sources: [{ ...notice, id: "update", reason: "STUDENT_CONFIRMED" }, notice],
}
const page: TaskPage = {
  items: [task], total: 1, limit: 10, offset: 0, inboxes: [{ id: "inbox-1", email: "student@demo.example" }],
}
const initial: Revision = {
  version: 1, created_at: when, actor: "system", change_type: "created", reason_code: "NEW_NOTICE",
  changed_fields: { title: { old: null, new: task.title } }, source_id: "original",
}
const extension: Revision = {
  version: 2, created_at: when, actor: "student", change_type: "extended", reason_code: "CONFIRMED_NOTICE",
  changed_fields: { deadline_date: { old: "2027-02-10", new: "2027-02-12" } }, source_id: "update",
}

function open(route: string, handler: (path: string, init: RequestInit) => Response | undefined = () => undefined) {
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    const path = url.split("/api/v1")[1]
    if (path === "/me") return Response.json({ id: "demo", mode: "demo", profile_complete: true, csrf_token: "test-csrf" })
    expect(new Headers(init.headers).get("X-CSRF-Token")).toBe("test-csrf")
    const custom = handler(path, init)
    if (custom) return custom
    if (path === "/reviews/count") return Response.json({ total: 2 })
    if (path === "/tasks/task-1") return Response.json(task)
    if (path === "/tasks/task-1/revisions") return Response.json({ items: [extension, initial] })
    if (path.startsWith("/communications/")) return Response.json({
      ...notice, sender: "College office", expired: false,
      quotes: [path.includes("original") ? "Criteria will be confirmed." : "<b>New deadline</b>"],
    })
    return Response.json(page)
  })
  vi.stubGlobal("fetch", fetch)
  render(<MemoryRouter initialEntries={[route]}><App /></MemoryRouter>)
  return fetch
}

describe("stored demo tasks", () => {
  it("reveals the category filter when switching from search to a sidebar category", async () => {
    const user = userEvent.setup()
    const fetch = open("/tasks?q=award")
    expect(await screen.findByLabelText("Search saved tasks")).toHaveValue("award")
    await user.click(screen.getByRole("link", { name: "Exams" }))
    expect(screen.getByRole("combobox", { name: "Category" })).toHaveValue("exam")
    expect(screen.getByLabelText("Search saved tasks")).toHaveValue("")
    expect(fetch.mock.calls.some(([url]) => url.endsWith("/tasks?category=exam"))).toBe(true)
  })

  it("preserves search and filters when returning from a task", async () => {
    const user = userEvent.setup()
    const fetch = open("/tasks")
    expect(await screen.findByText(/Confirm the eligibility criteria/)).toBeVisible()
    expect(screen.getByText("Needs review", { selector: "span" })).toBeVisible()
    fireEvent.change(screen.getByLabelText("Search saved tasks"), { target: { value: "scholarship" } })
    await user.click(screen.getByRole("button", { name: "Search" }))
    await user.click(screen.getByRole("button", { name: "Filters" }))
    await user.selectOptions(screen.getByLabelText("Review"), "true")
    await user.click(await screen.findByRole("link", { name: task.title }))
    expect(await screen.findByText("Current task · Version 2")).toBeVisible()
    await user.click(screen.getByRole("link", { name: "Back to tasks" }))
    expect(await screen.findByLabelText("Search saved tasks")).toHaveValue("scholarship")
    expect(screen.getByLabelText("Review")).toHaveValue("true")
    await waitFor(() => expect(fetch.mock.calls.filter(([url]) => url.endsWith("/tasks?q=scholarship&needs_review=true"))).toHaveLength(2))
  })

  it("follows each revision to its own plain-text evidence and distinguishes dates from times", async () => {
    const fetch = open("/tasks/task-1")
    expect(await screen.findByText("<b>New deadline</b>")).toBeVisible()
    expect(screen.getByText("Due 12 Feb 2027")).toBeVisible()
    expect(screen.getByText(/10 Feb 2027/)).toBeVisible()
    expect(screen.getByText("Version 2 · Extended")).toBeVisible()
    expect(screen.getAllByText(/9 Jan 2027.*IST/).length).toBeGreaterThan(0)
    await userEvent.click(screen.getByRole("link", { name: "View source for version 1" }))
    expect(await screen.findByText("Criteria will be confirmed.")).toBeVisible()
    expect(screen.queryByText("Open in Gmail")).toBeNull()
    expect(fetch.mock.calls.some(([url]) => url.endsWith("/communications/original?task_id=task-1"))).toBe(true)
  })

  it("keeps saved facts visible while retrying history and hides expired evidence", async () => {
    let failed = false
    open("/tasks/task-1", path => {
      if (path.startsWith("/communications/")) return Response.json({ ...notice, expired: true, quotes: [] })
      if (path.endsWith("revisions")) {
        if (failed) return Response.json({ items: [initial] })
        failed = true
        return Response.json({ error: { message: "History unavailable." } }, { status: 503 })
      }
    })
    expect(await screen.findByText("Excerpt expired")).toBeVisible()
    expect(screen.getByText("History unavailable.")).toBeVisible()
    expect(screen.getByText("Due 12 Feb 2027")).toBeVisible()
    await userEvent.click(screen.getByRole("button", { name: "Try again" }))
    expect(await screen.findByText("No changes since creation.")).toBeVisible()
  })

  it("keeps filters on error, clears no matches and offers setup for an empty inbox", async () => {
    let attempt = 0
    open("/tasks?category=exam", path => {
      if (path.includes("exam") && !attempt++) return Response.json({ error: { message: "Try later" } }, { status: 503 })
      return Response.json({ ...page, items: [], total: 0 })
    })
    await userEvent.click(await screen.findByRole("button", { name: "Try again" }))
    expect(await screen.findByText("No matches")).toBeVisible()
    expect(screen.getByLabelText("Category")).toHaveValue("exam")
    await userEvent.click(screen.getByRole("button", { name: "Clear filters" }))
    expect(await screen.findByRole("link", { name: "Open connected accounts" })).toHaveAttribute("href", "/accounts")
  })

  it("pages through results and resets the offset for a new inbox", async () => {
    const fetch = open("/tasks", path => Response.json({ ...page, total: 2, limit: 1, offset: path.includes("offset=1") ? 1 : 0 }))
    await userEvent.click(await screen.findByRole("button", { name: "Next" }))
    expect(await screen.findByText("Showing 2–2 of 2 tasks")).toBeVisible()
    await userEvent.selectOptions(screen.getByLabelText("Inbox"), "inbox-1")
    expect(await screen.findByText("Showing 1–1 of 2 tasks")).toBeVisible()
    expect(fetch.mock.lastCall?.[0]).toMatch(/tasks\?account_id=inbox-1$/)
  })

  it("shows a safe way back when a task no longer exists", async () => {
    open("/tasks/removed", () => Response.json({}, { status: 404 }))
    expect(await screen.findByRole("heading", { name: "Task unavailable" })).toBeVisible()
    expect(screen.getByRole("link", { name: "Back to tasks" })).toHaveAttribute("href", "/tasks")
  })
})


const proposed = {
  id: "change-1", account_id: "inbox-1", reason: "CONFIRM_EXTENSION", targets: [task], can_separate: true,
  source: { ...notice, subject: "[Demo] Extension proposed", sender: "Department", expired: false, quotes: ["New date is 14 February."] },
}
const queue = { tasks: [task], proposals: [proposed], inboxes: page.inboxes, total: 2 }

describe("human review", () => {
  it("shows evidence and requires an explicit deadline to apply a proposal", async () => {
    let saved = false
    const fetch = open("/reviews", path => {
      if (path === "/reviews") return Response.json(saved ? { ...queue, proposals: [], total: 1 } : queue)
      if (path === "/extractions/change-1/resolve") {
        saved = true
        return Response.json({ task_id: task.id })
      }
      if (path === "/reviews/count") return Response.json({ total: saved ? 1 : 2 })
    })
    fireEvent.click(await screen.findByText("Extension proposed"))
    expect(await screen.findByText("Criteria will be confirmed.")).toBeVisible()
    expect(screen.getByText("New date is 14 February.")).toBeVisible()
    expect(screen.getByText("Save decision")).toBeDisabled()
    fireEvent.click(screen.getByLabelText("Accept extension"))
    const day = screen.getByLabelText("Verified new deadline")
    expect(day).toBeRequired()
    expect(day).toHaveValue("")
    fireEvent.change(day, { target: { value: "2027-02-14" } })
    fireEvent.click(screen.getByText("Save decision"))
    expect(await screen.findByText("Decision saved.")).toBeVisible()
    expect(await screen.findByRole("link", { name: "Review, 1 pending" })).toBeVisible()
    const call = fetch.mock.calls.find(([url]) => url.endsWith("/resolve"))
    expect(call?.[1].method).toBe("POST")
    expect(JSON.parse(String(call?.[1].body))).toEqual({
      decision: "confirm", task_id: task.id, expected_version: 2, deadline: { day: "2027-02-14" },
    })
  })

  it("leaves an uncertain suggestion pending without posting", async () => {
    const fetch = open("/reviews", path => path === "/reviews" ? Response.json(queue) : undefined)
    fireEvent.click(await screen.findByText("Extension proposed"))
    fireEvent.click(screen.getByText("Review later"))
    expect(await screen.findByText("Left for later. No changes saved.")).toBeVisible()
    expect(await screen.findByText("Extension proposed")).toBeVisible()
    expect(fetch.mock.calls.every(([, init]) => init.method === "GET")).toBe(true)
  })

  it("saves only the corrected eligibility field and reloads the queue", async () => {
    let saved = false
    const fetch = open("/reviews", (path, init) => {
      if (path === "/reviews") return Response.json({ ...queue, tasks: saved ? [] : [task], proposals: [], total: saved ? 0 : 1 })
      if (init.method === "PATCH") {
        saved = true
        return Response.json({ ...task, version: 3, review_reasons: [] })
      }
    })
    fireEvent.click(await screen.findByText(task.title))
    fireEvent.change(screen.getByLabelText("Eligibility criteria"), { target: { value: "All students" } })
    fireEvent.click(screen.getByText("Save correction"))
    expect(await screen.findByText("Nothing to review")).toBeVisible()
    const call = fetch.mock.calls.find(([, init]) => init.method === "PATCH")
    expect(JSON.parse(String(call?.[1].body))).toEqual({ expected_version: 2, eligibility: "All students" })
  })

  it("keeps a local edit on conflict and requires confirmation against the latest version", async () => {
    let conflicted = false
    const fetch = open("/tasks/task-1", (path, init) => {
      if (path !== "/tasks/task-1") return
      if (init.method === "PATCH" && !conflicted) {
        conflicted = true
        return Response.json({}, { status: 409 })
      }
      if (conflicted) return Response.json({ ...task, title: "Latest scholarship", version: 3 })
    })
    fireEvent.click(await screen.findByText("Edit task"))
    fireEvent.change(screen.getByLabelText("Required action"), { target: { value: "Upload form" } })
    fireEvent.click(screen.getByText("Save correction"))
    expect(await screen.findByText("Latest saved version · 3")).toBeVisible()
    expect(screen.getByLabelText("Required action")).toHaveValue("Upload form")
    fireEvent.click(screen.getByText("Apply changes to latest version"))
    await screen.findByText(/Saved version 3/)
    const bodies = fetch.mock.calls.filter(([, init]) => init.method === "PATCH").map(([, init]) => JSON.parse(String(init.body)))
    expect(bodies).toEqual([{ expected_version: 2, action: "Upload form" }, { expected_version: 3, action: "Upload form" }])
  })
})
