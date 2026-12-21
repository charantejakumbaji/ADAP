# ADAP AI

ADAP AI will turn college emails into explainable opportunities and deadlines. **Milestone 1** gives each student a private account, a profile and an empty dashboard. The app can run without Google credentials or an AI service. It needs a Neon database for normal use. Docker is optional.

Start with the [eight-step build summary](docs/milestone-1-summary.md) for a mentor presentation. See also the [architecture and ER diagram](docs/architecture.md), [API contract](docs/api.md) and [screen designs](docs/ui-ux/01-screens.md).

## Run this configured workspace

The development database is already migrated. In two PowerShell terminals, start at the repository root. For a new checkout, follow the setup below first.

**Terminal 1 · FastAPI**

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload --host 127.0.0.1 --port 8000 --no-access-log
```

**Terminal 2 · React**

```powershell
Set-Location frontend
npm.cmd run dev
```

Open [ADAP AI](http://localhost:5173). Use `localhost` in the browser for both services so the cookies and allowed origin match. Check [database readiness](http://localhost:8000/health) for `{"status":"ok"}` or browse the [API schemas](http://localhost:8000/docs). Press Ctrl+C in each terminal to stop.

Choose **Demo login** for a synthetic profile, or register with an email and a 12–128 character password. Enter college, department and year of study, then save. Edit the profile and sign in again to check persistence. Leave unknown CGPA and backlog values blank. The empty dashboard is intentional. Gmail sync and AI are future milestones.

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

From the same `backend` directory, apply the migration and confirm the revision.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

The first migration is `0001_identity_profiles`. Repeating `upgrade head` applies only pending changes. If the database has [scaled to zero](https://neon.com/docs/introduction/scale-to-zero), the first request can take a few seconds. The API checks connections before use, recycles them after 120 seconds and retries a failed checkout once. A continuing outage returns a safe error. Check the branch, both URLs and connectivity before retrying.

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

## Test and build

From the repository root, run

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Set-Location ..\frontend
npm.cmd test
npm.cmd run build
```

Pytest overrides the database environment, skips the developer's environment file and uses temporary in-memory SQLite. Test mode rejects PostgreSQL URLs. The tests include a migration round trip, session rotation, user isolation and simulated Google responses. Vitest and React Testing Library mock the API. The production build type-checks the client and writes static assets to `frontend/dist`.

## Security and pilot limits

- Passwords are hashed with Argon2id. Access and refresh cookies are HttpOnly and SameSite=Lax. The database holds token digests. The default access lifetime is 15 minutes and refresh expires seven days after sign-in. Signing in again replaces the previous session.
- The server checks the origin and a custom header on writes. Student profile writes also require a session-specific CSRF token. The authenticated session determines the student ID. Logs omit request URLs and sensitive payloads.
- Demo accounts expire after 24 hours by default. Creating another demo removes expired demo rows. Use synthetic data for demos. Profile deletion is available through the API and retains the login.
- The rate limiter runs in one API process. The pilot has no password reset, email verification or multi-device sessions. Before a deployment, use HTTPS, set `COOKIE_SECURE=true`, keep the API and frontend on the same site, configure the exact allowed origin and route browser deep links to `index.html`. Keep OAuth callback query strings out of proxy logs too.

## Prepare for Milestone 2

Enable the [Gmail API](https://developers.google.com/workspace/gmail/api/quickstart/python#enable_the_api) in Google Cloud, configure the test audience and select a consenting test inbox. Prepare a web client ID and secret for a separate mailbox consent flow. The planned local callback is `http://localhost:8000/api/v1/accounts/gmail/callback`. This endpoint is still to be built.

Keep the client secret in local backend configuration. Request only [Gmail read-only access](https://developers.google.com/workspace/gmail/api/auth/scopes) when the student chooses to connect. It is a restricted scope, so review verification requirements before any public rollout. Before storing offline tokens, add separate server-side keys for token encryption and mailbox identification, then implement disconnect and deletion. Milestone 1 has no mailbox access or email sending.
