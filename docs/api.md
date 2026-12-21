# ADAP AI · Implemented API

Run the [setup](../README.md) and open [interactive API documentation](http://localhost:8000/docs) for the generated schemas. Paths below start with `/api/v1` unless marked otherwise. The [architecture](architecture.md) also lists future routes.

### Browser contract

- Send cookies with `credentials: "include"` and JSON with `Content-Type: application/json`. Use a frontend and API on the same site, including the same hostname in local development.
- Browser mutations require the configured `Origin` and `X-Requested-With: ADAP`. For profile and Gmail account mutations also send `X-CSRF-Token` from the latest session response. The frontend sends this header on private reads too. A stale tab gets a 403 if the cookies changed to another student's session. Reload to restore the current session. Use the app to exercise writes, since an unconfigured API explorer lacks these headers.
- Successful sign-in and refresh set two HttpOnly, SameSite=Lax cookies. A session response contains `id`, `email` (null for demos), `mode` (real or demo), `profile_complete` and `csrf_token`. Only the CSRF value belongs in frontend memory.
- On a protected request returning 401, attempt one refresh. Retry with the new CSRF token only for the same student. If refresh fails, return to login. Never retry a registration as a refresh.

### Routes

| Method and path | Successful response and effect |
|---|---|
| `GET /health` | 200 with `status` equal to `ok` after a database readiness query. Also available at unversioned `/health`. |
| `GET /auth/config` | 200 with `google_enabled` and `demo_enabled`. No provider secrets. |
| `POST /auth/register` | 201 with a new session. Requires `email` and a 12–128 character `password`. Creates an identity and default preferences. |
| `POST /auth/login` | 200 with a session for the email and password. A new sign-in replaces the previous session. |
| `GET /auth/google/start` | Browser navigation, 303 to Google or 404 when disabled. Requested scopes are `openid email profile`. |
| `GET /auth/google/callback` | Google redirects here. Verify state, PKCE, ID token and nonce, then set cookies and redirect to the frontend. Failure returns to `/login?error=google`. |
| `POST /demo/sessions` | 201 with a new expiring synthetic student and profile. No credentials. |
| `GET /me` | 200 with the signed-in student's session. Requires an active access cookie. |
| `POST /auth/refresh` | 200 with a new session response. Atomically replaces both cookies without extending the original refresh expiry. |
| `POST /auth/logout` | 204, clears cookies and revokes matching server-side digests even after access expiry. |
| `POST /me/profile` | 201 with the created profile. A second creation returns 409. |
| `GET /me/profile` | 200 with the caller's profile or 404 if setup has not been completed. |
| `PATCH /me/profile` | 200 with the updated profile and incremented version. Send only changed fields. |
| `DELETE /me/profile` | 204, deletes this student's academic profile. The login and preferences remain. The next session read reports incomplete setup. |
| `GET /accounts` | Lists the caller's accounts and whether live Gmail is configured. Response history includes up to six recent runs per account. |
| `POST /accounts/gmail/authorize` | Start Gmail authorization. Send `{}` to add an inbox or `{"account_id":"…"}` to reconnect a particular inbox. Use the returned `authorization_url` for one browser navigation. Demo sessions add or reconnect a synthetic inbox and return `null` for the URL. |
| `GET /accounts/gmail/callback` | Validates the one-use state, signed-in student and mailbox selection. Exchanges the code for a Gmail grant using PKCE, then redirects to `/accounts` with a safe `gmail` outcome. |
| `POST /accounts/{id}/sync` | 202 with a queued sync run or the account's existing queued or running job. |
| `GET /sync-runs/{id}` | Returns the caller's run status and counts for polling. |
| `GET /accounts/{id}/communications` | Returns `{ "items": [...] }` with owned message metadata for this mailbox. Each item has `id`, `sender`, `subject`, `received_at`, `snippet` and `is_demo`. `limit` defaults to 25 and accepts 1–100. `offset` defaults to 0 and accepts 0–10,000. Text is untrusted. |
| `POST /accounts/{id}/disconnect` | Stops new syncs, clears local credentials and attempts remote revocation. Preserves imports. |
| `DELETE /accounts/{id}` | Disconnects and deletes the selected mailbox, its imports and its sync runs. A live mailbox purge requires sign-in within the previous 10 minutes. |

### Profile data

The server supplies `profile_complete` and `version`. Ownership comes from the session. Requests cannot supply a user ID. All fields below are editable. The first three are required on creation and cannot be cleared. Unknown numeric facts remain null.

| Field | Validation |
|---|---|
| `college`, `department` | Trimmed text, 2–120 characters each |
| `academic_year` | Integer 1–6, meaning year of study |
| `cgpa` | 0–10, up to two decimal places, or null |
| `graduation_year` | Integer 2000–2100 or null |
| `active_backlogs` | Integer 0–100 or null. Zero explicitly means none. |
| `skills`, `interests` | Each list holds up to 20 unique, nonblank strings of 1–50 characters. The form accepts comma-separated entries. |
| `career_goals` | Up to 500 characters. Defaults to an empty string. |

### Connected account data

- The account list contains `gmail_enabled` and `accounts`. Each account has `id`, `provider`, display `email`, `is_demo`, `status`, `last_synced_at`, `coverage_start`, `coverage_end`, `message_count` and `history`. Coverage shows the oldest and newest imported message timestamps. Live mailbox labels are masked. Synthetic imports have `is_demo: true`. A demo session supports up to three inboxes.
- Account status is `active`, `syncing`, `needs_reconnect`, `error` or `disconnected`. The app uses `needs_reconnect` when Google reports expired or revoked access.
- A sync run includes `id`, `account_id`, `is_demo`, `status`, `mode`, `created_at`, `started_at`, `finished_at`, `available_at`, `retry_attempt`, `seen_count`, `imported_count`, `duplicate_count`, `failed_count`, `truncated` and an optional safe `error_code`. States are `queued`, `running`, `succeeded`, `partial`, `failed` and `canceled`. Modes distinguish `initial`, `incremental` and `resync`.
- A disconnect or purge response contains `revocation`. Its values are `revoked`, `failed` or `not_required`. A remote failure still leaves local credentials cleared. Remove access from Google Account settings if ADAP could not revoke it.
- The callback redirects to `/accounts?gmail=connected` on success. Safe outcomes such as `failed`, `duplicate`, `wrong_mailbox` and `expired` explain common errors without showing provider details. Gmail access tokens, refresh tokens, mailbox fingerprints and OAuth verifiers stay server-side.

### Errors

The JSON envelope is `{"error":{"code":"…","message":"…","fields":{"college":"…"}}}`. The optional `fields` map contains safe validation messages. Login returns the same 401 for an unknown email and an incorrect password.

| Status | Meaning |
|---|---|
| 401 | Sign-in required, incorrect credentials or expired session |
| 403 | Origin, custom request header or CSRF check failed, or a live purge needs a recent sign-in |
| 404 | Missing profile, disabled feature, unknown route or an account or run outside the signed-in student's ownership |
| 409 | A unique resource already exists or the account cannot sync in its current state |
| 422 | Validation failed |
| 429 | Per-client attempt limit reached. Wait for the configured window. |
| 500 / 503 | Unexpected failure or unavailable database. No raw exception details are returned. |

The rate limit is per client address and endpoint in a single process. The defaults allow ten attempts per minute for login, registration, demo creation, Google sign-in start and Gmail authorization start independently. Application-level permissions still apply whether or not a screen shows a control.
