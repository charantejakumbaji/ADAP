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
| `GET /accounts/{id}/communications` | Returns `{ "items": [...] }` with owned message metadata for this mailbox. Each item has `id`, `sender`, `subject`, `received_at`, `snippet`, `is_demo` and `extraction` (null when the notice is unsupported, or Gmail extraction is disabled and no run exists). `limit` defaults to 25 and accepts 1–100. `offset` defaults to 0 and accepts 0–10,000. Text is untrusted. |
| `POST /communications/{id}/extract` | No request body. Use the session and CSRF headers. Runs one owned message or returns its saved result. The demo accepts approved synthetic notices. Regular sessions use local Ollama for Gmail when enabled. |
| `POST /accounts/{id}/disconnect` | Stops new syncs, clears local credentials and attempts remote revocation. Preserves imports. |
| `DELETE /accounts/{id}` | Disconnects and deletes the selected mailbox, its imports and its sync runs. A live mailbox purge requires sign-in within the previous 10 minutes. |

### Single-notice extraction

The POST result and the GET item's non-null `extraction` use the same shape. Opening an inbox never calls a model.

| Field | Meaning |
|---|---|
| `status` | `ready`, `running`, `success`, `failed` or `unavailable`. Check this even for HTTP 200. |
| `provider`, `model` | Configured provider and model for a new attempt or the original ones for a saved success. |
| `tasks` | Current saved tasks with `id`, `title`, nullable `action` and `needs_review`. |
| `pending`, `rejected` | Counts of suggestions awaiting a decision or dismissed. A successful result may have no candidates. |
| `error` | Safe guidance or null. Provider response bodies stay private. |

Repeat a failed POST to retry. A saved result is reused, including empty results, review items and later student edits. A concurrent attempt on the same message returns 409. The local server accepts one Gmail extraction at a time and returns 409 when busy. An interrupted run can be retried after two minutes for demos or seven minutes for Gmail. Missing session gives 401, failed CSRF gives 403, foreign or unsupported IDs give 404, inactive inbox gives 409, Groq throttling gives 429 and disabled server settings give 503. Provider errors are mapped to safe failed states. A blocked prompt or unverified Gmail draft returns `status: "success"` with a pending source-only review item and no task.

### Saved tasks

Task and review routes require sign-in and return only the student's own inbox data for the current mode. Demo sync can create tasks. Gmail sync imports messages and waits for the student to select one for extraction. Signed-out requests receive 401. Missing, deleted and other students' records return the same 404 for an individual resource. Invalid parameters return 422. IDs are UUIDs.

| Request | Result |
|---|---|
| `GET /tasks` | `items`, filtered `total`, `limit`, `offset` and owned demo `inboxes` with `id` and `email`. Pending change notices stay outside the list. A foreign inbox filter matches zero tasks. |
| `GET /tasks/{task_id}` | One current task in the same format as a list item. |
| `GET /communications/{communication_id}?task_id={task_id}` | Requires a linked extraction for that task and message. Returns `id`, `subject`, `sender`, `received_at`, `expired` and exact plain-text `quotes`. After 24 hours the evidence expires and the quotes array is empty. Render all text literally. |
| `GET /tasks/{task_id}/revisions` | `items` newest version first. Each has `version`, `created_at`, `actor`, `change_type`, `reason_code`, `changed_fields` keyed by field with `old` and `new` values, and nullable `source_id` for the motivating communication. |

List parameters are optional and combine with AND. For example, `GET /api/v1/tasks?q=lab&category=internship&needs_review=true`.

- `q` searches titles and actions for a literal substring, case-insensitive, up to 100 characters. `account_id` selects an inbox.
- `category` accepts assignment, exam, internship, event or scholarship. `progress` accepts open, completed or dismissed. `needs_review` is a boolean.
- `sort=deadline` orders by calendar day in India with missing deadlines last. `sort=created` shows newest first. `limit` defaults to 10 (1–100), `offset` to 0 (0–10,000).

A task contains `id`, `account_id`, `version`, `created_at`, `title`, `kind`, `category`, `action`, `progress`, `notice_state`, `deadline_state`, `deadline_date`, `deadline_at`, `eligibility_text`, `review_reasons` (unresolved field names), `review_details` (explanations), `protected_fields` and `sources`. Optional facts can be null. Each source has a communication `id`, `subject`, `received_at`, link `reason`, `provider` and `model`. Quote text is fetched separately. Student matching, priority and confidence scores remain future work.

### Human review and corrections

| Request | Contract |
|---|---|
| `GET /reviews/count` | Returns `total` for the navigation badge. Each active task with unresolved fields counts once, plus one per pending extraction. |
| `GET /reviews` | Returns `total`, `inboxes`, flagged `tasks` and `proposals`. Each proposal includes extraction `id`, `account_id`, `reason`, bounded `source` evidence, eligible `targets` with current versions, and `can_separate`. |
| `PATCH /tasks/{task_id}` | Requires `expected_version` and at least one of `title`, `category`, `action`, `deadline`, `eligibility`. Returns the saved task. Text accepts 1–500 trimmed characters. Categories match the list filter. Omitted fields remain unchanged. Null action, deadline or eligibility reopens that field for review. |
| `POST /extractions/{extraction_id}/resolve` | Send `decision` with `reject`, `separate` or `confirm`. Only confirmation takes a matching `task_id`, `expected_version` and, for an extension, a verified later `deadline`. Returns `task_id` or null on rejection. |

Both writes require the browser mutation headers and current CSRF token. Never submit a student ID. A stale version, an unavailable match or a repeated decision returns 409. Reload to compare the latest version before resubmitting. Review later leaves the record untouched. The `needs_review` filter and queue include only active flagged tasks. Cancellation keeps historical flags but stops review prompts.

Example correction with an optional 24-hour clock in IST. Omit `clock` for a calendar date with no hour.

```json
{"expected_version": 1, "action": "Register", "deadline": {"day": "2027-02-14", "clock": "17:00"}}
```

### Opening a live Gmail source

Each task source reference and evidence response includes the communication's `is_demo` flag. The Gmail shortcut is available in Connected accounts, Tasks and Review for regular sessions and live sources.

`GET /communications/{communication_id}/gmail` is a browser navigation for a regular session. It checks the imported message owner and Gmail account, validates the stored provider ID and returns a 303 to Google's account chooser with a Gmail web destination. It returns 404 for synthetic, missing, malformed or foreign sources. The URL carries no tokens or email address. Direct navigation is best effort. Choose the matching mailbox and use subject and date as a fallback. The endpoint does not call a model or request more permissions.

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
