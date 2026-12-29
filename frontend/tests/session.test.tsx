import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"
import { App } from "@/App"
import type { Session } from "@/api/client"

const signedIn: Session = {
  id: "test-student", email: "student@example.test", mode: "real",
  profile_complete: true, csrf_token: "sample",
}

const signedOut = () => Response.json({ error: { code: "unauthorized", message: "Sign in." } }, { status: 401 })

function open(path: string, handler: (route: string, options: RequestInit) => Response | undefined = () => undefined) {
  const fetch = vi.fn((url: string, options: RequestInit) => {
    const route = new URL(url, "http://localhost").pathname.replace(/^.*\/api\/v1/, "")
    const reply = handler(route, options)
    if (reply) return Promise.resolve(reply)
    if (route === "/auth/config") return Promise.resolve(Response.json({ google_enabled: false, demo_enabled: true }))
    if (route === "/accounts") return Promise.resolve(Response.json({ gmail_enabled: false, accounts: [] }))
    if (route === "/reviews/count") return Promise.resolve(Response.json({ total: 0 }))
    if (route === "/tasks") return Promise.resolve(Response.json({ items: [], total: 0, limit: 4, offset: 0, inboxes: [] }))
    return Promise.resolve(signedOut())
  })
  vi.stubGlobal("fetch", fetch)
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
  return fetch
}

describe("public home", () => {
  it("walks through the example locally and starts a labelled demo only on request", async () => {
    const fetch = open("/", route => {
      if (route === "/demo/sessions") return Response.json({ ...signedIn, mode: "demo", email: null })
    })
    const user = userEvent.setup()
    expect(await screen.findByRole("heading", { name: "Your inbox, in order." })).toBeVisible()
    await user.click(screen.getByRole("button", { name: "Extract task" }))
    expect(screen.getByRole("heading", { name: "Submit database project" })).toBeVisible()
    await user.click(screen.getByRole("button", { name: "View source" }))
    expect(screen.getByText("18 March at 5 PM IST")).toBeVisible()
    expect(fetch.mock.calls.some(([url]) => url.endsWith("/demo/sessions"))).toBe(false)
    await user.click(screen.getByRole("button", { name: "Try demo" }))
    expect(await screen.findByText("Demo mode")).toBeVisible()
    expect(screen.getByLabelText("Workspace")).toBeInTheDocument()
  })

  it("switches sample days, updates the evidence and recovers from an empty day", async () => {
    open("/")
    const user = userEvent.setup()
    await user.click(await screen.findByRole("button", { name: /Operating Systems quiz/ }))
    expect(screen.getByText("Prof. Arjun Das")).toBeVisible()
    await user.click(screen.getByRole("button", { name: /Friday, 19 March/ }))
    expect(screen.getByText("19 March at 2 PM IST")).toBeVisible()
    await user.click(screen.getByRole("button", { name: /Sunday, 21 March/ }))
    expect(screen.queryByRole("button", { name: "Extract task" })).toBeNull()
    await user.click(screen.getByRole("button", { name: "Back to Thursday" }))
    expect(screen.getByText("18 March at 5 PM IST")).toBeVisible()
  })

  it("leaves the sample accessible without offering a disabled demo", async () => {
    open("/", route => {
      if (route === "/auth/config") return Response.json({ demo_enabled: false, google_enabled: false })
    })
    expect(await screen.findByRole("link", { name: "See how" })).toHaveAttribute("href", "#how-it-works")
    expect(screen.queryByRole("button", { name: "Try demo" })).toBeNull()
    await userEvent.click(screen.getAllByRole("link", { name: "Sign in" })[0])
    expect(await screen.findByLabelText("Email address")).toBeVisible()
  })
})

describe("authentication", () => {
  it("highlights only upcoming open tasks without review flags and switches sorting", async () => {
    const task = {
      id: "future", title: "Next assignment", deadline_date: "2098-12-10", progress: "open",
      deadline_state: "date_only", notice_state: "active", review_reasons: [],
    }
    const fetch = open("/", route => {
      if (route === "/me") return Response.json(signedIn)
      if (route === "/tasks") return Response.json({
        total: 5, inboxes: [], items: [
          { ...task, id: "past", deadline_date: "2001-01-01" },
          { ...task, id: "cancelled", notice_state: "cancelled" },
          { ...task, id: "done", progress: "completed" },
          { ...task, id: "uncertain", review_reasons: ["deadline"] },
          task,
        ],
      })
    })
    await screen.findByText("5 saved tasks")
    expect(screen.getByRole("link", { name: "View task" })).toHaveAttribute("href", "/tasks/future")
    await userEvent.click(screen.getByRole("button", { name: "Recent" }))
    expect(screen.getByRole("button", { name: "Recent" })).toHaveAttribute("aria-pressed", "true")
    expect(fetch.mock.calls.some(([url]) => url.includes("tasks?sort=created"))).toBe(true)
  })

  it("groups late UTC deadlines on the Indian calendar and clears a day selection", async () => {
    const clock = vi.useFakeTimers({ toFake: ["Date"] })
    clock.setSystemTime(new Date("2027-03-15T20:00:00Z"))
    try {
      open("/dashboard", route => {
        if (route === "/me") return Response.json(signedIn)
        if (route === "/tasks") return Response.json({
          total: 1, items: [{
            id: "overnight", title: "Lab report", deadline_at: "2027-03-15T21:30:00Z",
            progress: "open", notice_state: "active", review_reasons: [],
          }],
        })
      })
      const user = userEvent.setup()
      expect(await screen.findByRole("button", { name: /Tuesday, 16 March 2027, 1 task/ })).toHaveAttribute("aria-current", "date")
      await user.click(screen.getByRole("button", { name: /Monday, 15 March/ }))
      expect(screen.getByText("No deadlines to show for this day.")).toBeVisible()
      await user.click(screen.getByRole("button", { name: "Next week" }))
      expect(screen.getByRole("button", { name: /Monday, 22 March/ })).toBeVisible()
      await user.click(screen.getByRole("button", { name: "Today" }))
      expect(screen.getByRole("button", { name: /Tuesday, 16 March/ })).toHaveAttribute("aria-pressed", "true")
      expect(screen.getByRole("link", { name: /Lab report/ })).toHaveAttribute("href", "/tasks/overnight")
      await user.click(screen.getByRole("button", { name: "Clear date" }))
      expect(screen.getByText("By deadline")).toBeVisible()
    } finally {
      clock.useRealTimers()
    }
  })

  it("shows saved task and review data in the dashboard", async () => {
    const fetch = open("/dashboard", route => {
      if (route === "/me") return Response.json(signedIn)
      if (route === "/reviews/count") return Response.json({ total: 1 })
      if (route === "/communications/sample") return Response.json({
        subject: "Cloud computing", received_at: "2027-03-12T10:30:00Z",
        sender: "Course office", quotes: ["Hand in your work by 18 March."],
      })
      if (route === "/tasks") return Response.json({
        total: 1, limit: 4, offset: 0, inboxes: [],
        items: [{
          id: "notice-1", title: "Cloud computing assignment", deadline_date: "2027-03-18",
          deadline_state: "date_only", notice_state: "active", review_reasons: ["action"],
          sources: [{ id: "sample", provider: "demo", model: "synthetic" }],
        }],
      })
    })
    expect(await screen.findByRole("heading", { name: "1 saved task" })).toBeVisible()
    expect(await screen.findByRole("link", { name: /Cloud computing assignment/ })).toHaveAttribute("href", "/tasks/notice-1")
    expect(await screen.findByText("1 item needs your attention.")).toBeVisible()
    expect(screen.queryByText("No tasks yet")).toBeNull()
    const source = screen.getByRole("button", { name: "Source email for Cloud computing assignment" })
    expect(fetch.mock.calls.some(([url]) => url.includes("/communications/"))).toBe(false)
    await userEvent.click(source)
    expect(await screen.findByText("Hand in your work by 18 March.")).toBeVisible()
    expect(fetch.mock.calls.some(([url]) => url.endsWith("/communications/sample?task_id=notice-1"))).toBe(true)
    await userEvent.click(source)
    expect(screen.queryByText("Verified quotes")).toBeNull()
  })

  it("keeps theme controls out of the headers and carries the saved choice into the workspace", async () => {
    localStorage.setItem("adap-theme", "dark")
    open("/login", route => {
      if (route === "/demo/sessions") return Response.json({ ...signedIn, mode: "demo", email: null })
    })
    const user = userEvent.setup()
    try {
      expect(await screen.findByRole("button", { name: "Settings" })).toBeVisible()
      expect(screen.queryByRole("button", { name: /^(Light|Dark) mode$/ })).toBeNull()
      await waitFor(() => expect(document.documentElement.dataset.theme).toBe("dark"))
      await user.click(await screen.findByRole("button", { name: "Demo login" }))
      await waitFor(() => expect(screen.getByRole("heading", { name: "Dashboard" })).toHaveFocus())
      expect(screen.queryByRole("button", { name: "Settings" })).toBeNull()
      const profile = screen.getByRole("button", { name: "Profile menu for Demo student" })
      await user.click(profile)
      const dialog = document.querySelector<HTMLDialogElement>(".theme-settings")!
      dialog.showModal = () => { dialog.open = true }
      await user.click(screen.getByRole("button", { name: "Settings" }))
      expect(profile).toHaveAttribute("aria-expanded", "false")
      expect(screen.getByRole("radio", { name: "Dark" })).toBeChecked()
      expect(screen.queryByRole("button", { name: /^(Light|Dark) mode$/ })).toBeNull()
      expect(document.documentElement.dataset.theme).toBe("dark")
    } finally {
      localStorage.removeItem("adap-theme")
      delete document.documentElement.dataset.theme
    }
  })

  it("keeps account actions in the profile menu, including in the collapsed sidebar", async () => {
    open("/dashboard", route => {
      if (route === "/me") return Response.json(signedIn)
      if (route === "/me/profile") return Response.json({}, { status: 404 })
    })
    const user = userEvent.setup()
    const profile = await screen.findByRole("button", { name: "Profile menu for student" })
    expect(profile).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByRole("link", { name: "Student profile" })).toBeNull()
    expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull()
    await user.click(profile)
    const options = within(screen.getByRole("group", { name: "Account options" }))
    expect(options.getByText(signedIn.email!)).toBeVisible()
    await user.keyboard("{ArrowDown}")
    expect(options.getByRole("link", { name: "Student profile" })).toHaveFocus()
    await user.keyboard("{ArrowDown}")
    expect(options.getByRole("button", { name: "Settings" })).toHaveFocus()
    await user.keyboard("{Escape}")
    expect(profile).toHaveFocus()
    expect(profile).toHaveAttribute("aria-expanded", "false")
    await user.click(profile)
    await user.click(screen.getByRole("button", { name: "Collapse sidebar" }))
    expect(profile).toHaveAttribute("aria-expanded", "false")
    await user.click(profile)
    await user.click(screen.getByRole("link", { name: "Student profile" }))
    expect(await screen.findByRole("heading", { name: "Student profile" })).toBeVisible()
    expect(profile).toHaveAttribute("aria-expanded", "false")
  })

  it("offers Light, Dark and System only inside Personalization", async () => {
    const user = userEvent.setup()
    localStorage.setItem("adap-theme", "dark")
    try {
      open("/")
      const trigger = await screen.findByRole("button", { name: "Settings" })
      expect(screen.queryByRole("button", { name: /^(Light|Dark) mode$/ })).toBeNull()
      // jsdom lacks the native modal methods.
      const dialog = screen.getByRole("dialog", { hidden: true }) as HTMLDialogElement
      dialog.showModal = () => { dialog.open = true }
      dialog.close = () => { dialog.open = false }
      expect(screen.queryByRole("radio", { name: "System" })).toBeNull()
      await user.click(trigger)
      const settings = within(screen.getByRole("group", { name: "Personalization" }))
      expect(settings.getAllByRole("radio")).toHaveLength(3)
      expect(settings.getByRole("radio", { name: "Dark" })).toBeChecked()
      await user.click(settings.getByRole("radio", { name: "System" }))
      expect(localStorage.getItem("adap-theme")).toBe("system")
      expect(document.documentElement).not.toHaveAttribute("data-theme")
      await user.click(screen.getByRole("button", { name: "Close settings" }))
      await user.click(trigger)
      expect(settings.getByRole("radio", { name: "System" })).toBeChecked()
      await user.click(settings.getByRole("radio", { name: "Light" }))
      expect(localStorage.getItem("adap-theme")).toBe("light")
      expect(document.documentElement.dataset.theme).toBe("light")
    } finally {
      localStorage.removeItem("adap-theme")
      delete document.documentElement.dataset.theme
    }
  })

  it("protects the dashboard, labels both fields and focuses the first invalid value", async () => {
    const fetch = open("/dashboard")
    const user = userEvent.setup()
    const email = await screen.findByLabelText("Email address")
    await user.click(screen.getByRole("button", { name: "Sign in" }))
    expect(email).toHaveAccessibleDescription("Enter a valid email address.")
    expect(screen.getByLabelText("Password")).toHaveAttribute("aria-invalid", "true")
    await waitFor(() => expect(email).toHaveFocus())
    expect(fetch.mock.calls.some(([url]) => url.endsWith("/auth/login"))).toBe(false)
    expect(screen.getByRole("button", { name: "Sign in with Google" })).toBeDisabled()
  })

  it("rejects a mismatched password confirmation before registration", async () => {
    open("/register")
    fireEvent.change(await screen.findByLabelText("Email address"), { target: { value: signedIn.email } })
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "x".repeat(12) } })
    fireEvent.click(screen.getByRole("button", { name: "Register" }))
    expect(screen.getByLabelText("Confirm password")).toHaveAccessibleDescription("The passwords do not match.")
  })

  it("checks the registration password length before posting", async () => {
    const fetch = open("/register")
    fireEvent.change(await screen.findByLabelText("Email address"), { target: { value: signedIn.email } })
    for (const label of ["Password", "Confirm password"]) {
      fireEvent.change(screen.getByLabelText(label), { target: { value: "x".repeat(11) } })
    }
    fireEvent.click(screen.getByRole("button", { name: "Register" }))
    expect(screen.getByLabelText("Password")).toHaveAttribute("aria-invalid", "true")
    expect(fetch.mock.calls.some(([url]) => url.endsWith("/auth/register"))).toBe(false)
  })

  it("uses the cookie API and directs a new user to setup, then saves with CSRF", async () => {
    const fetch = open("/login", (route, options) => {
      if (route === "/auth/login") return Response.json({ ...signedIn, profile_complete: false })
      if (route === "/me/profile" && options.method === "GET") return Response.json({}, { status: 404 })
      if (route === "/me/profile" && options.method === "POST") {
        return Response.json({ ...JSON.parse(String(options.body)), version: 1, profile_complete: true })
      }
    })

    const password = "x".repeat(12)
    fireEvent.change(await screen.findByLabelText("Email address"), { target: { value: signedIn.email } })
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: password } })
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }))
    const college = await screen.findByLabelText("College")
    const read = fetch.mock.calls.find(([url, options]) => url.endsWith("/me/profile") && options.method === "GET")
    expect(new Headers(read?.[1].headers).get("X-CSRF-Token")).toBe(signedIn.csrf_token)
    expect(fetch).toHaveBeenCalledWith(expect.stringMatching(/\/auth\/login$/), expect.objectContaining({
      method: "POST",
      credentials: "include",
      body: JSON.stringify({ email: signedIn.email, password }),
    }))
    fireEvent.change(college, { target: { value: "Sample College" } })
    fireEvent.change(screen.getByLabelText("Department"), { target: { value: "IT" } })
    fireEvent.change(screen.getByLabelText("Year of study"), { target: { value: "3" } })
    fireEvent.click(screen.getByRole("button", { name: "Save and continue" }))
    expect(await screen.findByText("No tasks yet")).toBeVisible()
    const save = fetch.mock.calls.find(([url, options]) => url.endsWith("/me/profile") && options.method === "POST")
    const headers = new Headers(save?.[1].headers)
    expect(headers.get("X-CSRF-Token")).toBe(signedIn.csrf_token)
    expect(headers.get("X-Requested-With")).toBe("ADAP")
    expect(screen.queryByText("Demo mode")).not.toBeInTheDocument()
  })

  it("shows an explicit demo banner and signs out without retaining the workspace", async () => {
    open("/login", route => {
      if (route === "/demo/sessions") return Response.json({ ...signedIn, mode: "demo", email: null })
      if (route === "/auth/logout") return new Response(null, { status: 204 })
    })
    const user = userEvent.setup()
    await user.click(await screen.findByRole("button", { name: "Demo login" }))
    expect(await screen.findByText("Demo mode")).toBeVisible()
    expect(screen.getByText("Synthetic emails")).toBeVisible()
    await waitFor(() => expect(screen.getByRole("heading", { name: "Dashboard" })).toHaveFocus())
    await user.click(screen.getByRole("button", { name: /Profile menu/ }))
    await user.click(screen.getByRole("button", { name: "Sign out" }))
    expect(await screen.findByText("Welcome back")).toBeVisible()
    expect(screen.queryByText("Demo mode")).toBeNull()
  })

  it("restores an expired session once and keeps an incomplete profile out of the dashboard", async () => {
    const fetch = open("/dashboard", route => {
      if (route === "/auth/refresh") return Response.json({ ...signedIn, profile_complete: false })
      if (route === "/me/profile") return Response.json({}, { status: 404 })
    })
    expect(await screen.findByLabelText("College")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: /Profile menu/ }))
    expect(screen.getByRole("link", { name: "Student profile" })).toHaveAttribute("href", "/profile/setup")
    expect(fetch.mock.calls.filter(([url]) => url.endsWith("/auth/refresh"))).toHaveLength(1)
    expect(screen.queryByText("No tasks yet")).toBeNull()
  })

  it("explains an unsuccessful Google callback and only links to the backend when enabled", async () => {
    open("/login?error=google", route => {
      if (route === "/auth/config") return Response.json({ google_enabled: true, demo_enabled: false })
    })
    expect(await screen.findByRole("alert")).toHaveTextContent("Google sign-in did not finish")
    expect(await screen.findByRole("link", { name: "Sign in with Google" })).toHaveAttribute(
      "href", expect.stringMatching(/\/auth\/google\/start$/),
    )
    expect(screen.queryByRole("button", { name: "Demo login" })).toBeNull()
  })
})
