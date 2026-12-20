# 02 · User flows

[Screen map](01-screens.md) · [Open the prototype](mockups/index.html) · [Stage 0 architecture](../architecture.md)

Use these steps to walk a mentor through the design. The linked pages show synthetic snapshots. The steps describe how the planned app responds, including actions that the static pages cannot persist.

**Demo snapshot** — Monday 11 January 2027, 09:00 IST. The student studies IT in year 3, graduates in 2027 and has an 8.1 CGPA. Active backlogs are unknown. Two items need attention, a possible deadline extension and a missing eligibility fact.

## 1. Onboard a new student

1. Open [Login](mockups/login.html). Offer a clearly separate **Try demo** path. A demo starts with `POST /demo/sessions` and opens the [Dashboard](mockups/dashboard.html) with a synthetic inbox and simulated clock. It never requests Gmail access.
2. For a real session, choose [Register](mockups/register.html) and create a local login through `POST /auth/register`. Sign in with `POST /auth/login` if needed. Read `GET /me` before displaying private data.
3. Open [Profile setup](mockups/profile.html). Explain how each field affects matching. Save known values with `PATCH /me/profile`. A blank backlog field means unknown. Zero is a positive statement that the student has no active backlogs.
4. Open [Connected accounts](mockups/accounts.html). Explain read-only access, excerpt retention and how to disconnect. If the student skips consent, show the empty dashboard with a link back to this screen.
5. After explicit consent, request `POST /accounts/gmail/authorize`. The student chooses an account at Google. The server validates the return through `GET /accounts/gmail/callback`. If consent is cancelled, preserve the profile and return to the disconnected state.
6. Refresh `GET /accounts`. Let the student start the first manual sync. Show coverage, any skipped messages and a route to the review queue. A connected inbox can still have zero tasks.

## 2. Connect a second Gmail account

**Future flow.** Stage 0 limits each student to one mailbox. In v1 show the existing account and explain this limit. Never overwrite the first connection, purge it or start another consent request just because a student explored this option.

1. In a future live session, open [Connected accounts](mockups/accounts.html) and choose **Add another Gmail account**. Keep the current mailbox visible.
2. Explain that each mailbox syncs and disconnects independently. Open a fresh read-only consent request with explicit account selection.
3. On return, verify the student's session and mailbox identity on the server. If consent fails, leave the original account untouched. If the same mailbox returns, point to its existing card.
4. For a distinct mailbox, show a second card with a safe account label and **Never synced**. Start its first manual sync only on request.
5. Label each task and review item with its source account. Keep duplicate detection within each account. Disconnecting or deleting the second mailbox leaves the first mailbox and its tasks intact.

**Required design decision** — replace the one-row-per-user constraint with a per-user mailbox uniqueness rule. Define add versus reconnect in the OAuth flow, expose safe account labels and carry account identity through list filters and detail links. Existing per-account sync and deletion paths can then be evaluated for reuse.

## 3. Use the dashboard each morning

1. Check the [Dashboard](mockups/dashboard.html) mode, date and last successful sync. For stale results, start a manual sync and keep the previous results visible with their timestamp.
2. Read the next action, its deadline and why it appears first. D17 registration is due tomorrow, 12 January. Its test is a separate event on 16 January.
3. Open [Task detail](mockups/task-detail.html) for the source excerpt, extraction confidence, eligibility checks, priority reason and revision history. A pending extension links to [Review](mockups/review.html).
4. Use [Tasks](mockups/tasks.html) to search loaded titles and actions or filter by kind, status, eligibility or date. Use [Calendar](mockups/calendar.html) to plan the week. A date-only deadline has no invented cutoff time.
5. Check [Notifications](mockups/notifications.html). Marking a reminder read changes only that reminder. Mark a task complete after doing the work. A completion records progress in ADAP and never submits an application.
6. Refresh the dashboard after changes. Keep confirmed work separate from unresolved suggestions and remove obsolete reminders.

## 4. Review an uncertain extraction

1. Open the [Review queue](mockups/review.html) from the dashboard. Read the reason and the allowed actions from `GET /reviews`.
2. Compare the disputed field to its source excerpt. For example, “register by 04/05” leaves both the date order and year uncertain. Keep the date unconfirmed and suppress its deadline reminder.
3. Choose the action that matches the issue.

   | Issue | Student action | Result |
   |---|---|---|
   | Ambiguous field on a task | Verify the source, then correct the field with the displayed version via `PATCH /tasks/{id}`. | The correction creates a revision and protects the edited field. |
   | Missing profile fact | Open [Profile setup](mockups/profile.html), supply the fact if known and return to the item. | Eligibility is recalculated. The original email stays unchanged. |
   | Possible duplicate or amendment | Compare both notices. Link, separate or reject through `POST /extractions/{id}/resolve`. | The suggestion receives a decision. Rejection leaves the existing task intact. |
   | Failed import with no accepted items | Retry an available source or ignore the failed import. | The queue shows the result without manufacturing a task. |

4. If the student cannot verify the answer, leave it pending. Show unavailable evidence explicitly. A missing excerpt is never a reason to guess.
5. On success, reread the item and queue. Remove it only when all blocking questions are resolved. A `409` means the task changed since it opened. Show the new revision and require a fresh decision.

## 5. Understand an eligibility result

1. Open the eligibility panel on [Task detail](mockups/task-detail.html). Read the published requirement next to the student's matching value.
2. Explain the outcome with the exact condition that determined it. The examples below use synthetic profile variations.

   | Result | What the student sees | Next step |
   |---|---|---|
   | **Eligible** | D17 accepts IT or CSE, requires the 2027 batch and at least 7.5 CGPA. IT, 2027 and 8.1 pass all three checks. | Review the application instructions. Eligibility never guarantees selection. |
   | **Not eligible** | With ECE in the same profile, the branch fails even though the batch and CGPA pass. | Show the failed rule and source. Allow a correction if the stored branch is wrong. Keep the opportunity discoverable. |
   | **Insufficient information** | A research internship requires zero active backlogs. The student's count is blank. | Show **Needs review** and link directly to the profile field. Keep the result unknown until it is supplied. |

3. When the student saves a profile correction, re-evaluate affected items using stored rules. With all other conditions met, zero backlogs passes and a positive count fails. Refresh the verdict, ranking and reminders without another model call.
4. Keep extraction confidence independent. A clear internship notice can have high extraction confidence while the student's eligibility remains unknown. If a condition fails and another is unknown, show the failure and keep the unresolved condition visible for review.

## 6. Apply a deadline extension

1. The student has one accepted D17 registration deadline of **12 Jan 2027** and a separate **16 Jan** test. A new message proposes **14 Jan** for registration.
2. Matching detects the same drive, batch and action. The [Review queue](mockups/review.html) shows old and proposed dates side by side with both sources. The [calendar](mockups/calendar.html) keeps 12 Jan until confirmation.
3. The student verifies the notice and confirms that it changes the same registration. Resolve the extraction with the intended task and current version. A stale version returns to comparison.
4. After success, show the same task with a 14 Jan deadline and a timeline entry recording 12 Jan → 14 Jan. Replace obsolete reminders using the student's settings. Keep the test on 16 Jan, preserve completion or dismissal and retain date-only precision.
5. If the student rejects the change, keep 12 Jan. If unsure, leave it pending. Replaying the same message must never produce a second task or reminder.

## 7. Recover from an expired token or failed sync

1. Open [Connected accounts](mockups/accounts.html). Read the connection status and last successful sync. If a run is active, follow `GET /sync-runs/{id}` instead of starting another.
2. For **Reconnect required**, start consent again for the same mailbox. If the selected mailbox differs, stop and explain the mismatch. Do not combine the histories.
3. For a temporary network or service failure, keep existing results, display a safe explanation and offer **Retry sync**. Use `POST /accounts/{id}/sync` and follow the returned run ID.
4. For a partial run, show the covered window, failure count and a review link. A history gap can require a bounded rescan. Never claim that the entire inbox is current.
5. Update the freshness indicator only after a successful result. If ADAP's own session expired, return to [Login](mockups/login.html) before resuming.

## 8. Disconnect or delete data

1. Choose the intended scope. Explain the exact consequences before showing the final confirmation.

   | Choice | Effect |
   |---|---|
   | **Disconnect** in [Connected accounts](mockups/accounts.html) | `POST /accounts/{id}/disconnect` stops sync and removes local credentials. Imported work remains. If Google revocation fails, explain how to remove access in Google account settings. |
   | **Delete imported data** in Connected accounts | `DELETE /accounts/{id}` disconnects and removes that source, its imports, derived tasks, revisions, reviews, feedback and reminders. The ADAP login and profile remain. |
   | **Delete ADAP account** in [Settings](mockups/settings.html) | `DELETE /me` removes all owned records including the profile and ends the session. |
   | **Reset demo** in a demo session | `POST /demo/reset` restores only this student's synthetic examples. No Gmail account is involved. |

2. For deletion, show the affected account or dataset, make **Cancel** easy to reach and require a recent login for real data. Cancel leaves everything unchanged. None of these actions deletes an email from Gmail.
3. Submit once. While awaiting confirmation, prevent a second submission. On error, explain which action failed and refresh the actual status before offering a retry.
4. On success, clear affected client data. Return to the disconnected card, empty account list, sign-in page or restored demo as appropriate.

## 9. Prepare a reply without sending it

1. Follow the source link from a task into the [Email assistant](mockups/assistant.html). Check the summary against the available excerpt.
2. Edit the local draft. For an unclear deadline, ask the organizer to confirm the date instead of writing an assumed one.
3. Copy the draft only on explicit request. If copying is unavailable, let the student select its text. The student may paste, review and send it independently in their own mail client.
4. Warn before discarding unsaved edits. Keep draft text out of persistent storage. ADAP never sends or creates a Gmail draft.
