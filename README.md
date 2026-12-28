# ADAP AI

ADAP AI will turn college emails into explainable opportunities and deadlines. **Milestone 2** adds read-only Gmail connections and sync to the student accounts and profiles from Milestone 1. Demo mode imports synthetic email without Google credentials or an AI service. The app uses Neon PostgreSQL for normal use. Docker is optional.

Read the build summaries to prepare for a mentor presentation. [Milestone 1](docs/milestone-1-summary.md) · [Milestone 2](docs/milestone-2-summary.md) · [Milestone 3 through task history](docs/milestone-3-preview.md)

Find the implementation details in the [architecture and ER diagram](docs/architecture.md), [API contract](docs/api.md) and [screen designs](docs/ui-ux/01-screens.md).

## Run this configured workspace

In two PowerShell terminals, start at the repository root. For a new checkout, follow the setup below first. Run database upgrades separately using the migration steps in section 2.

**Terminal 1 · FastAPI**

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload --host 127.0.0.1 --port 8000 --no-access-log
```

**Terminal 2 · React**

```powershell
Set-Location frontend
npm.cmd run dev
```

Open [ADAP AI](http://localhost:5173). Use `localhost` in the browser for both services so the cookies and allowed origin match. Check [database readiness](http://localhost:8000/health) for `{"status":"ok"}` or browse the [API schemas](http://localhost:8000/docs). Press Ctrl+C in each terminal to stop.

### Try the complete demo

1. Choose **Try demo** on the home page or **Demo login** on the sign-in page. The synthetic profile is ready to use and the demo banner identifies the session.
2. Open **Connected accounts**, select **Add demo inbox**, then **Sync now**. An existing demo inbox also needs a sync to pick up the new examples. The sample inbox has 27 messages, including two promotional and social examples skipped by default.
3. Open **Tasks** after sync finishes. One fresh default demo inbox yields seven saved tasks. Open **Operating Systems assignment**, compare the quotes with **Original task fields**, then choose **Edit task** to try a correction.
4. Open **Review**. A fresh demo starts with six flagged tasks and three proposed changes. Compare both sources before deciding. Use **Review later** when you cannot verify the facts. [Milestone 3 walkthrough](docs/milestone-3-preview.md#stage-374--human-review)
5. In **Connected accounts → View synthetic emails**, click **Extract task** under **Cloud computing assignment**. Follow the saved title to see its evidence and version 1. Four examples support this action. Try **Database Systems quiz** for an unclear deadline.
6. **Disconnect** stops sync and keeps the records. **Delete imported data** removes the selected inbox, its messages, tasks and revision history.

The demo inbox button defaults to offline Mock. For hosted extraction, set `AI_PROVIDER=groq` and `GROQ_API_KEY` in `backend/.env`, then restart FastAPI. Check the provider beside the button before clicking. Groq accepts only the approved synthetic notices. Sync stays offline for demos. Successful results are reused even if you switch providers. Try an unused example or another demo inbox to compare. [Stage 3.8 walkthrough](docs/milestone-3-preview.md#stage-38--extract-one-synthetic-notice)

### Extract one Gmail notice locally

1. Run Ollama on the same computer as FastAPI. Set the Ollama process to local-only mode with `OLLAMA_NO_CLOUD=1`. Install the model with `ollama pull qwen3:4b` if `ollama list` does not already show it. [Ollama local-only setup](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)
2. In the ignored `backend/.env`, set `GMAIL_LOCAL_EXTRACTION_ENABLED=true` and restart FastAPI. The existing `AI_PROVIDER` setting still controls demo extraction.
3. Sign in normally, open **Connected accounts**, sync a Gmail test inbox and expand **View imported emails**. Click **Extract task** on one synthetic notice you sent to that inbox. The first model load can take several minutes.
4. Open the saved title or **Tasks**. Uncertain fields appear in **Review**, with the verified quote and an **Open in Gmail** link. Repeated clicks reuse saved results. To retry an unavailable Ollama request, start Ollama and select **Retry extraction**.

Ollama receives the subject and up to 2,000 characters of the saved excerpt. Only a student's explicit click starts inference. [Gmail extraction walkthrough](docs/milestone-3-preview.md#stage-39--extract-one-gmail-notice-locally)

To try a regular account, register with an email and a 12–128 character password. Enter college, department and year of study, then save. Leave unknown CGPA and backlog values blank. Configure Gmail below to connect a real inbox.

## Set up a new checkout

Use Python 3.12 with the Windows Python launcher and Node.js 22.12 or newer with npm. The commands below use PowerShell. On macOS or Linux, use `python3.12`, `.venv/bin/python` and `npm` in place of the Windows executables.

### 1. Choose the database

In the [Neon Console](https://console.neon.tech/), select the project and its **development** branch. For a fresh project, create a [development branch](https://neon.com/docs/introduction/branching) first. Choose a schema-only copy if the parent contains private data. Under **Connect**, select the same database and role for both connections.

| Variable in `backend/.env` | Connection to copy | Used by |
|---|---|---|
| `DATABASE_URL` | Enable [connection pooling](https://neon.com/docs/connect/connection-pooling). The host includes `-pooler`. | Running API |
| `DATABASE_URL_DIRECT` | Disable connection pooling. The host omits `-pooler`. | Alembic migrations |
| `TEST_DATABASE_URL` | Keep the example value `sqlite+pysqlite:///:memory:`. | Isolated tests |

Keep `sslmode=require` on both PostgreSQL URLs. Copy the complete URLs with any additional connection parameters. Treat them like passwords. Never paste them into chat, source files or browser settings.

### 2. Install the backend

From the repository root, run

```powershell
Set-Location backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

Edit the ignored `backend/.env` using the table above. Keep the local settings in [the template](backend/.env.example) for HTTP development. The API reads this file and gives process environment variables priority. Check for old exported database variables before migrating. **Do not load the root `.env.local` into the API or migration shell.** The Neon CLI may have pulled credentials for a different branch there.

For a fresh setup, confirm the target Neon development branch before applying migrations. From the same `backend` directory, apply the migration and confirm the revision.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

Migration `0001_identity_profiles` creates the identity tables. `0002_gmail_sync` adds the account, import and sync-run tables. Repeating `upgrade head` applies pending changes. The first request can take a few seconds if the database has scaled to zero. The API checks connections before use, recycles them after 120 seconds and retries a failed checkout once. A continuing outage returns a safe error. Check the branch, both URLs and connectivity before retrying. [Neon scale to zero](https://neon.com/docs/introduction/scale-to-zero)

Revision `0003_task_history` adds AI runs, extractions, tasks and revisions. The next demo sync processes recognized synthetic notices, including older demo imports. Stage 3.7 reads those tables with no additional migration. [Persistence walkthrough](docs/milestone-3-preview.md#stage-36--save-tasks-and-their-history)

### 3. Install the frontend

In a new terminal at the repository root, run

```powershell
Set-Location frontend
npm.cmd ci
```

The default API base is `http://localhost:8000/api/v1`. For another address, set `VITE_API_BASE_URL` in `frontend/.env` using [the public template](frontend/.env.example). Every `VITE_*` value is public. The backend's `FRONTEND_ORIGIN` must match the exact browser origin, including the port. Now follow **Run this configured workspace**.

The root `package.json` and `neon.ts` belong to optional Neon tooling. Run `npm.cmd ci` at the root only if working with that configuration. The web app has its own package and lockfile under `frontend`. Running the app requires no Neon CLI or MCP connection.

## Enable Google sign-in (optional)

1. In Google Cloud, configure the [OAuth consent screen and test audience](https://developers.google.com/workspace/guides/configure-oauth-consent) and add the test accounts.
2. Create a [Web application OAuth client](https://developers.google.com/identity/protocols/oauth2/web-server). Add the exact redirect URI `http://localhost:8000/api/v1/auth/google/callback`.
3. Fill in `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `backend/.env`. Keep `GOOGLE_REDIRECT_URI` equal to the registered URI. Restart FastAPI and reload the login page.

This requests only `openid email profile`. The server checks the state, PKCE exchange, ID token and nonce. An email match alone cannot link a Google identity to a password account. With credentials blank the Google button explains its unavailable state. **Demo login** is enabled by default.

## Connect a real Gmail inbox

1. In Google Cloud, create a dedicated project for Gmail consent and enable the Gmail API. Keep optional Google sign-in in a separate project because Google can revoke grants for other clients in the same project. [Enable the Gmail API](https://developers.google.com/workspace/gmail/api/quickstart/python#enable_the_api) · [Google token revocation](https://developers.google.com/identity/protocols/oauth2/web-server#tokenrevoke)
2. In **Google Auth Platform → Branding**, register ADAP AI. In **Audience**, choose **External** and leave the publishing status on **Testing** for the college pilot. Add each consenting Gmail inbox under **Test users**. In **Data Access**, add `https://www.googleapis.com/auth/gmail.readonly`. [Configure the OAuth consent screen](https://developers.google.com/workspace/guides/configure-oauth-consent)
3. Under **Clients**, create a **Web application** OAuth client. Register the exact redirect for the flow you are configuring. The FastAPI server receives the redirect. [Create web OAuth credentials](https://developers.google.com/identity/protocols/oauth2/web-server#creatingcred)

   | Flow | Authorized redirect URI |
   |---|---|
   | Gmail connection | `http://localhost:8000/api/v1/accounts/gmail/callback` |
   | Optional Google sign-in in its own project | `http://localhost:8000/api/v1/auth/google/callback` |

4. In ignored `backend/.env`, set `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET` and `GMAIL_REDIRECT_URI` using the Gmail client and its exact redirect above. Populate `TOKEN_ENCRYPTION_KEY` and `MAILBOX_ID_KEY` with separate 32-byte base64url keys. Keep any existing valid keys. Restart the backend after saving. Leave Gmail credentials blank to run the synthetic demo only.
5. Sign in to a regular ADAP account, complete the profile and open **Connected accounts → Connect Gmail**. Select a test inbox and approve read-only access. After returning to ADAP AI, select **Sync now**. Repeat the connect flow for a second mailbox. If Google revokes or expires a grant, select **Reconnect** on the affected mailbox.
6. Expand **View imported emails** and choose **Open in Gmail**. Pick the matching mailbox in Google. Gmail may open the conversation or inbox instead of the exact message. Search by subject and date if needed. Live imports remain separate from the synthetic task and review experiment.

An External app in Testing supports up to **100 test users**. The Gmail grant and its refresh token expire **seven days after consent**. The backend refreshes short-lived access tokens during that window. [Google Cloud audience limits](https://support.google.com/cloud/answer/15549945)

Google classifies `gmail.readonly` as restricted. Public release requires restricted-scope verification, and storing Gmail data server-side requires a security assessment under Google's restricted-scope rules. [Gmail API scope requirements](https://developers.google.com/workspace/gmail/api/auth/scopes)

### Generate keys for a new checkout

Run this from `backend` after creating `.env` if either key is missing. It fills blank or absent keys directly in the ignored file and leaves existing values in place.

```powershell
@'
from pathlib import Path
from secrets import token_urlsafe

path = Path(".env")
lines = path.read_text(encoding="utf-8").splitlines()
for key in ("TOKEN_ENCRYPTION_KEY", "MAILBOX_ID_KEY"):
    matches = [i for i, line in enumerate(lines) if line.split("=", 1)[0].strip() == key]
    if len(matches) > 1:
        raise SystemExit(f"Keep one setting for {key} in .env, then retry.")
    if not matches:
        lines.append(f"{key}={token_urlsafe(32)}")
    elif not lines[matches[0]].partition("=")[2].strip():
        lines[matches[0]] = f"{key}={token_urlsafe(32)}"
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Gmail keys are configured in backend/.env.")
'@ | .\.venv\Scripts\python.exe -
```

### Rotate an existing key

1. Stop the backend and confirm the target database branch. Keep the existing keys in `backend/.env` during rotation. Generate and retain a new 32-byte base64url value in your secret store. Use Python's `secrets.token_urlsafe(32)` as in the previous script.
2. From `backend`, supply the replacement as `NEW_TOKEN_ENCRYPTION_KEY` or `NEW_MAILBOX_ID_KEY` in the rotation shell or through your secret manager. Set both if replacing both. For example, PowerShell can accept a replacement for the encryption key through a masked prompt.

   ```powershell
   $adapReplacement = Read-Host -Prompt 'New encryption key' -AsSecureString
   $env:NEW_TOKEN_ENCRYPTION_KEY = [pscredential]::new('adap', $adapReplacement).GetNetworkCredential().Password
   .\.venv\Scripts\python.exe -m app.services.mailbox_keys
   Remove-Item -LiteralPath Env:NEW_TOKEN_ENCRYPTION_KEY
   ```

3. After the command reports success, update the corresponding key in `backend/.env` or deployment secrets. Then restart the backend. The rotation updates encrypted values and mailbox fingerprints in one transaction. If it fails, keep the existing keys and diagnose before retrying. Keep old keys available in your secret store for any older database backup that used them.

### Sync settings

| Variable | Default and effect |
|---|---|
| `GMAIL_LOOKBACK_DAYS` | Default `30`, allowed `1`–`90` days for a first sync or bounded resync |
| `GMAIL_MESSAGE_CAP` | Default `100`, allowed `1`–`250` candidate messages per sync |
| `GMAIL_EXCERPT_CHARS` | Default `2000`, allowed `1`–`4000` cleaned body characters per message |
| `GMAIL_INCLUDE_PROMOTIONS`, `GMAIL_INCLUDE_SOCIAL` | Both `false`. Spam and trash are always skipped. |
| `SYNC_INTERVAL_MINUTES` | `30` minutes between scheduled syncs |
| `SYNC_WORKER_ENABLED` | `true` for the pilot. Keep it enabled to run queued jobs. |

Sync history shows new imports, duplicate IDs, failures and whether the run reached its import cap. The first sync imports recent mail. Later syncs read Gmail history. If Google expires that history, the next sync repeats the limited import. The connector records unreadable or oversized messages as failures and can continue with later messages. Mail outside the configured window or cap may be missing. [Gmail synchronization guide](https://developers.google.com/workspace/gmail/api/guides/sync)

## Test and build

From the repository root, run

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Set-Location ..\frontend
npm.cmd test
npm.cmd run build
```

Pytest overrides the database environment, skips the developer's environment file and uses temporary in-memory SQLite. Test mode rejects PostgreSQL URLs. Tests cover the migration round trip, session rotation, user isolation and mocked Gmail HTTP responses. Vitest and React Testing Library mock the API. The production build type-checks the client and writes static assets to `frontend/dist`.

## Security and pilot limits

The starting Milestone 1 audit passed 30 backend tests, 21 frontend tests and the production build. Live Google sign-in needs its own OAuth credentials. The app has one active session per user and profile deletion is available through the API.

- Passwords are hashed with Argon2id. Access and refresh cookies are HttpOnly and SameSite=Lax. The database holds token digests. The default access lifetime is 15 minutes and refresh expires seven days after sign-in. Signing in again replaces the previous session.
- The server checks the origin and a custom header on writes. Profile and connected-account writes also require a session-specific CSRF token. The authenticated session determines the student ID. Logs omit request URLs and sensitive payloads.
- Demo accounts expire after 24 hours by default. Cleanup cascades to their synthetic inboxes, imports and sync history. Profile deletion retains the ADAP login.
- Gmail refresh tokens are encrypted in the backend. Access tokens stay in memory. The app retains message IDs, sender, subject, time, snippet, bounded plain-text excerpt, a content hash and attachment names. Rendering treats all email text as untrusted. ADAP has read-only permission in Gmail.
- **Disconnect** stops import, erases ADAP's stored credential and attempts to revoke access at Google. **Delete imported data** also removes the inbox, its imports and its sync history from ADAP. Deleting a live inbox requires signing in within the previous 10 minutes. If revocation fails, remove ADAP AI under your Google Account's third-party connections. [Manage Google Account connections](https://myaccount.google.com/connections)
- The rate limiter and job runner are for one API process. After an abrupt shutdown, a claimed job that never finished is recovered after its two-hour deadline. The pilot has no password reset, email verification or multi-device sessions. Before a deployment, use HTTPS, set `COOKIE_SECURE=true`, keep the API and frontend on the same site, configure the exact allowed origin and route browser deep links to `index.html`. Keep OAuth callback query strings out of proxy logs too.

## Milestone 3 · Synthetic AI provider check

Set `AI_PROVIDER=mock` in `backend/.env` for the offline provider, or `AI_PROVIDER=groq` to use the hosted model with `GROQ_API_KEY`. From the project root, run the same command for either choice.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m app.ai.groq_smoke
```

From `backend`, run `.\.venv\Scripts\python.exe -m app.ai.evaluate` to check four more synthetic notices with the same provider. Groq uses one request per notice. Demo sync uses the offline mock provider and Tasks reads stored results. [Switch providers and follow the data through the code](docs/milestone-3-preview.md)

For Stage 3.4, run `python -m app.ai.evaluate --review` from `backend` with the virtual environment active. The command checks three synthetic notices with the selected provider, blocks an instruction override locally and shows how Python checks three deadline answers.

For Stage 3.5, use `python -m app.ai.evaluate --accuracy` from the same terminal. Groq processes 12 fixed synthetic notices in about two minutes. Mock replays the labels to check the scorer offline. [How to calculate and explain the scores](docs/milestone-3-preview.md#stage-35--measure-extraction-accuracy)
