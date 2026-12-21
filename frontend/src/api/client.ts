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

export type ImportedEmail = {
  id: string
  sender: string
  subject: string
  received_at: string
  snippet: string
  is_demo: boolean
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
  body?: Credentials | ProfileFields | { account_id?: string }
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
  importedEmails: (accountId: string, csrf: string) =>
    request<{ items: ImportedEmail[] }>(`/accounts/${encodeURIComponent(accountId)}/communications?limit=25&offset=0`, { csrf }),
}

export function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : "Could not reach ADAP AI. Check your connection and try again."
}
