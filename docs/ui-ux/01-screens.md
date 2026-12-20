# 01 · Screen map

[Open the screen gallery](mockups/index.html) · [Follow a student journey](02-user-flows.md) · [Explore components and states](04-ui-spec.md) · [Check the Stage 0 contract](../architecture.md)

The HTML pages are offline examples. All messages and profile values are synthetic. The pages never authenticate, sync, send mail or change a database. The routes below describe the **planned** product. Prefix each HTTP path with `/api/v1`. A table name identifies where a fact comes from. The browser only talks to the API.

## What every task must explain

A student should be able to challenge any decision. Show a compact reason beside the result on a task card, with the evidence and rule checks in [Task detail](mockups/task-detail.html). A small calendar entry or notification opens the same explanation. Keep this information reachable on a phone without hovering.

| Question | Example for Drive D17 on 11 January 2027 | Source of truth |
|---|---|---|
| Where did this come from? | Synthetic placement notice for Drive D17. Open the dated email excerpt containing the registration date. | Follow `tasks` → `extractions` → `ai_runs` → `communications`. Use `GET /tasks/{id}` and `GET /communications/{id}`. |
| How clear is the extraction? | **High** for the original registration date. The notice explicitly says “register by 12 January 2027”. The proposed extension still needs confirmation. | Proposed evidence label from validated `extractions.evidence`, `facts` and source-related review reasons. See the limits below. |
| Can I apply? | **Eligible**. IT is accepted, the graduation year matches 2027 and 8.1 CGPA meets the 7.5 minimum. | `eligibility_rules` and `eligibility_results` for the displayed `task_revisions` version and current `profiles` version. |
| Why is this near the top? | **Soon · due tomorrow**. The accepted date is 12 Jan. The time is unspecified. | The API ranks open `tasks` using confirmed timing, eligibility and relevance. Render its reason and urgency using `preferences.timezone`. |
| What still needs my decision? | A second email suggests 14 Jan. The original date stays visible until the student decides. | `GET /reviews` combines pending `extractions`, failed `communications` and flagged tasks. Only accepted changes appear in `task_revisions`. |

## Account and onboarding

| Screen and purpose | What the student sees and where it comes from | Main actions |
|---|---|---|
| [Login](mockups/login.html) · Start a session | Local username and password inputs and a separate demo entry. `GET /me` identifies a returning session from `users`. | Sign in with `POST /auth/login`, open registration or start a synthetic session with `POST /demo/sessions`. |
| [Register](mockups/register.html) · Create a student account | Blank local credentials and validation feedback. Gmail consent is separate. | `POST /auth/register` creates `users`, `profiles` and `preferences`. Continue to profile setup after sign-in. |
| [Profile setup](mockups/profile.html) · Personalize results | Branch, year of study, graduation year, CGPA out of 10, active backlogs and interests from `GET /me/profile` → `profiles`. | Save known facts with `PATCH /me/profile`. Leave unknown fields blank. Return from a review to update one fact and recheck eligibility. |
| [Connected accounts](mockups/accounts.html) · Control Gmail access | Source, connection state, last sync, coverage and failures from `GET /accounts` → `connected_accounts` and `GET /sync-runs/{id}` → `sync_runs`. | Connect or reconnect through `POST /accounts/gmail/authorize` and the server's `GET /accounts/gmail/callback`. Sync with `POST /accounts/{id}/sync`. Disconnect with `POST /accounts/{id}/disconnect` or purge with `DELETE /accounts/{id}`. |
| [Settings](mockups/settings.html) · Manage reminders and privacy | Timezone, reminders, lead time, optional date-only reminder time and external processing consent from `GET /me/preferences` → `preferences`. Session mode comes from `GET /me` → `users`. | Save with `PATCH /me/preferences`, edit profile, manage accounts, sign out with `POST /auth/logout` or confirm full deletion with `DELETE /me`. Reset a demo with `POST /demo/reset`. |

## Daily work

| Screen and purpose | What the student sees and where it comes from | Main actions |
|---|---|---|
| [Dashboard](mockups/dashboard.html) · Choose the next action | Prioritized work and upcoming dates from `GET /tasks`, unresolved items from `GET /reviews`, reminders from `GET /notifications` and last sync from `GET /accounts`. Uses `tasks`, `eligibility_results`, `extractions`, `communications`, `notifications` and `connected_accounts`. | Open a task, inspect a review, view the calendar, read reminders or start a manual sync. |
| [Tasks](mockups/tasks.html) · Find and compare work | `GET /tasks` returns cards from `tasks` and `eligibility_results` with computed urgency and reasons. Filter by kind, progress, notice state, eligibility, review status or time window. | Search titles and actions in loaded results, clear filters, load another page, open details or update progress with `PATCH /tasks/{id}`. |
| [Task detail](mockups/task-detail.html) · Check and correct one item | The five explanations above, progress, notice status and a timeline from `GET /tasks/{id}/revisions` → `task_revisions`. Keep the student's completion state distinct from an organizer's cancellation. | Open evidence, review a proposed change, correct fields, complete, dismiss or reopen using a versioned `PATCH /tasks/{id}`. Submit structured feedback to `POST /tasks/{id}/feedback` → `feedback`. |
| [Review queue](mockups/review.html) · Resolve uncertainty | `GET /reviews` provides reasons and permitted resolutions. Compare source excerpts, current values and suggestions from `communications`, `extractions`, `tasks` and `eligibility_results`. | Confirm a link, separate items or reject a suggestion via `POST /extractions/{id}/resolve`. Correct a task or profile. Failed imports with no accepted candidates allow `POST /communications/{id}/retry` or `POST /communications/{id}/ignore`. |
| [Calendar](mockups/calendar.html) · Plan by day | `GET /tasks` for the visible window supplies `tasks` deadlines and event ranges. `GET /me/preferences` supplies the display zone. A date without a time stays date-only. | Move between dates, inspect a day's agenda, open task detail or review an unclear date. Keep unconfirmed dates out of the confirmed schedule. |
| [Email assistant](mockups/assistant.html) · Understand a notice and prepare a reply | `GET /tasks/{id}` and `GET /communications/{id}` supply verified task facts and available excerpts from `tasks`, `extractions` and `communications`. The mock summary and draft are examples. | Compare the summary to the excerpt, edit a draft locally, copy it for manual use or discard it. No send action, Gmail draft creation or automatic submission. |
| [Notifications](mockups/notifications.html) · Catch due reminders | `GET /notifications` returns due, uncancelled reminders from `notifications` linked to the current task revision. | Open the associated task, mark a reminder read with `PATCH /notifications/{id}` or change reminder settings. |

## Shared surfaces

- **Demo banner** appears on every mockup. In the product, use `GET /me` → `users.mode` to show **Demo · Synthetic emails** and a simulated date. Identify synthetic items individually. Demo users can reset or exit without entering credentials. Disable Gmail authorization. For a real session, use `GET /accounts` → `connected_accounts.status` to distinguish **Live Gmail**, **Gmail disconnected** and **Gmail not connected**. Show the last successful sync separately.
- **[Screen gallery](mockups/index.html)** links the examples for a mentor walkthrough. **[State gallery](mockups/states.html)** demonstrates loading, empty, error and review treatments. Both are documentation pages with local examples only. Neither requires an API route or database table.

## Where Stage 0 stops

| Design request | Scope and fallback |
|---|---|
| Extraction confidence | Stage 0 has no confidence score. Proposed qualitative labels describe the supporting text only. **High** needs clear, validated evidence for the displayed facts. **Limited** means partial or conflicting support. **Unavailable** covers missing or expired evidence and failed extraction. Missing profile facts affect eligibility independently. Never invent a probability or let confidence authorize a merge. |
| Card evidence and totals | Define a compact source reference, evidence label and short reasons in the task list response before implementation. Until available, link to detail and mark missing values unavailable. The planned collections use cursors. Count only loaded results unless the API supplies totals. |
| Source privacy | Live storage excludes the complete sender, subject and email body. Use the source type, received date, task reference and retained excerpt. If an excerpt expires, say so. Richer example text in the mockups is synthetic. |
| Second Gmail account | Stage 0 enforces one `connected_accounts` row per student. A second mailbox is a future design. [Flow 2](02-user-flows.md#2-connect-a-second-gmail-account) describes the contract changes. |
| Search and calendar | The API supports task filters and time windows. Full-dataset text search would need a new query contract. The calendar reads ADAP tasks only. No Google Calendar access is implied. |
| Assistant | Stage 0 defines extraction only. Build a summary from accepted facts and an editable local template if needed. Generating free-form text would require a separately approved contract. There is no draft storage table or outbound mail endpoint. |
