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
  method?: "GET" | "POST" | "PATCH"
  body?: Credentials | ProfileFields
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
}

export function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : "Could not reach ADAP AI. Check your connection and try again."
}
