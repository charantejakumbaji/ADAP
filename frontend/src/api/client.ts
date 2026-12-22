export type Session = {
  id: string
  email: string | null
  mode: "real" | "demo"
  profile_complete: boolean
  csrf_token: string
}

export type ProfileFields = {
  college: string
  department: string
  academic_year: number
  cgpa: number | null
  graduation_year: number | null
  active_backlogs: number | null
  interests: string[]
  skills: string[]
  career_goals: string
}

export type Profile = ProfileFields & { version: number; profile_complete: boolean }
export type Credentials = { email: string; password: string }
export type AuthConfig = { google_enabled: boolean; demo_enabled: boolean }
export type FieldErrors = Record<string, string>

export type AccountStatus = "active" | "syncing" | "needs_reconnect" | "error" | "disconnected"
export type SyncStatus = "queued" | "running" | "succeeded" | "partial" | "failed" | "canceled"

export type SyncRun = {
  id: string
  account_id: string
  is_demo: boolean
  status: SyncStatus
  mode: "initial" | "incremental" | "resync" | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  available_at: string
  retry_attempt: number
  seen_count: number
  imported_count: number
  duplicate_count: number
  failed_count: number
  truncated: boolean
  error_code: string | null
}

export type ConnectedAccount = {
  id: string
  email: string
  provider: "gmail"
  status: AccountStatus
  is_demo: boolean
  last_synced_at: string | null
  coverage_start: string | null
  coverage_end: string | null
  history: SyncRun[]
  message_count: number
}

export type AccountList = { gmail_enabled: boolean; accounts: ConnectedAccount[] }
export type SourceRef = {
  id: string
  is_demo: boolean
  subject: string
  received_at: string
  reason: string | null
  provider: string
  model: string
}

export type DemoTask = {
  id: string
  account_id: string
  version: number
  title: string
  kind: "task" | "event" | "opportunity" | "deadline"
  category: "assignment" | "exam" | "internship" | "event" | "scholarship" | null
  action: string | null
  progress: "open" | "completed" | "dismissed"
  notice_state: "active" | "cancelled"
  deadline_state: "absent" | "unclear" | "date_only" | "exact"
  deadline_date: string | null
  deadline_at: string | null
  created_at: string
  eligibility_text: string | null
  review_reasons: string[]
  review_details: Record<string, string>
  protected_fields: string[]
  sources: SourceRef[]
}

export type TaskPage = {
  items: DemoTask[]
  inboxes: { id: string; email: string }[]
  total: number
  limit: number
  offset: number
}

export type TaskSource = Pick<SourceRef, "id" | "subject" | "received_at" | "is_demo"> & {
  sender: string
  expired: boolean
  quotes: string[]
}

export type Deadline = { day: string; clock?: string }
export type Correction = {
  expected_version: number
  title?: string
  category?: NonNullable<DemoTask["category"]>
  action?: string | null
  eligibility?: string | null
  deadline?: Deadline | null
}
export type Proposal = {
  id: string
  account_id: string
  reason: string
  source: TaskSource
  targets: DemoTask[]
  can_separate: boolean
}
export type Reviews = {
  tasks: DemoTask[]
  proposals: Proposal[]
  total: number
  inboxes: TaskPage["inboxes"]
}
export type Decision =
  | { decision: "reject" | "separate" }
  | { decision: "confirm"; task_id: string; expected_version: number; deadline?: Deadline }

export type Revision = {
  version: number
  actor: "system" | "student"
  change_type: string
  reason_code: string
  created_at: string
  source_id: string | null
  changed_fields: Record<string, { old: unknown; new: unknown }>
}

export type ExtractionState = {
  status: "ready" | "running" | "success" | "failed" | "unavailable"
  provider: string
  model: string
  tasks: { id: string; title: string; action: string | null; needs_review: boolean }[]
  pending: number
  rejected: number
  error: string | null
}

export type ImportedEmail = {
  id: string
  sender: string
  subject: string
  received_at: string
  snippet: string
  is_demo: boolean
  extraction?: ExtractionState | null
}

type Authorization = { authorization_url: string | null }
type DisconnectResult = { revocation: "revoked" | "failed" | "not_required" }

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly fields: FieldErrors = {},
  ) {
    super(message)
  }
}

const base = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1").replace(/\/$/, "")

type RequestOptions = {
  method?: "GET" | "POST" | "PATCH" | "DELETE"
  body?: Credentials | ProfileFields | { account_id?: string } | Correction | Decision
  csrf?: string
}

async function request<T>(path: string, { method = "GET", body, csrf }: RequestOptions = {}): Promise<T> {
  const headers = new Headers({ Accept: "application/json" })
  if (body) headers.set("Content-Type", "application/json")
  if (method !== "GET") headers.set("X-Requested-With", "ADAP")
  if (csrf) headers.set("X-CSRF-Token", csrf)

  const response = await fetch(base + path, {
    method,
    headers,
    credentials: "include",
    cache: "no-store",
    body: body ? JSON.stringify(body) : undefined,
  })
  if (response.status === 204) return undefined as T
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new ApiError(response.status, data?.error?.message || "Request failed. Try again.", data?.error?.fields)
  }
  return response.json()
}

// A single in-flight refresh prevents simultaneous requests rotating the same cookie twice.
let refreshing: Promise<Session> | undefined

export const api = {
  config: () => request<AuthConfig>("/auth/config"),
  googleUrl: base + "/auth/google/start",
  gmailUrl: (id: string) => base + "/communications/" + encodeURIComponent(id) + "/gmail",
  signIn: (action: "login" | "register", body: Credentials) =>
    request<Session>("/auth/" + action, { method: "POST", body }),
  demo: () => request<Session>("/demo/sessions", { method: "POST" }),
  me: () => request<Session>("/me"),
  refresh: () => {
    refreshing ??= request<Session>("/auth/refresh", { method: "POST" })
      .finally(() => { refreshing = undefined })
    return refreshing
  },
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  profile: (csrf: string) => request<Profile>("/me/profile", { csrf }),
  saveProfile: (body: ProfileFields, csrf: string, exists: boolean) =>
    request<Profile>("/me/profile", { method: exists ? "PATCH" : "POST", body, csrf }),
  accounts: (csrf: string) => request<AccountList>("/accounts", { csrf }),
  savedTasks: (query: string, csrf: string) => request<TaskPage>(query ? "/tasks?" + query : "/tasks", { csrf }),
  task: (id: string, csrf: string) => request<DemoTask>(`/tasks/${encodeURIComponent(id)}`, { csrf }),
  correctTask: (id: string, body: Correction, csrf: string) =>
    request<DemoTask>(`/tasks/${encodeURIComponent(id)}`, { method: "PATCH", body, csrf }),
  reviews: (csrf: string) => request<Reviews>("/reviews", { csrf }),
  reviewCount: (csrf: string) => request<{ total: number }>("/reviews/count", { csrf }),
  resolve: (id: string, body: Decision, csrf: string) =>
    request<{ task_id: string | null }>(`/extractions/${encodeURIComponent(id)}/resolve`, { method: "POST", body, csrf }),
  revisions: (id: string, csrf: string) =>
    request<{ items: Revision[] }>(`/tasks/${encodeURIComponent(id)}/revisions`, { csrf }),
  taskSource: (id: string, taskId: string, csrf: string) =>
    request<TaskSource>(`/communications/${encodeURIComponent(id)}?task_id=${encodeURIComponent(taskId)}`, { csrf }),
  authorizeGmail: (csrf: string, accountId?: string) =>
    request<Authorization>("/accounts/gmail/authorize", {
      method: "POST", body: accountId ? { account_id: accountId } : {}, csrf,
    }),
  syncAccount: (accountId: string, csrf: string) =>
    request<SyncRun>(`/accounts/${encodeURIComponent(accountId)}/sync`, { method: "POST", csrf }),
  disconnectAccount: (accountId: string, csrf: string) =>
    request<DisconnectResult>(`/accounts/${encodeURIComponent(accountId)}/disconnect`, { method: "POST", csrf }),
  deleteAccount: (accountId: string, csrf: string) =>
    request<DisconnectResult>(`/accounts/${encodeURIComponent(accountId)}`, { method: "DELETE", csrf }),
  extractTask: (id: string, csrf: string) =>
    request<ExtractionState>(`/communications/${encodeURIComponent(id)}/extract`, { method: "POST", csrf }),
  importedEmails: (accountId: string, csrf: string) =>
    request<{ items: ImportedEmail[] }>(`/accounts/${encodeURIComponent(accountId)}/communications?limit=25&offset=0`, { csrf }),
}

export function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : "Could not reach ADAP AI. Check your connection and try again."
}
