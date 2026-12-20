# 04 · UI specification

[Screen map](01-screens.md) · [User flows](02-user-flows.md) · [Style guide](03-style-guide.md) · [Open the mockups](mockups/index.html)

The HTML files illustrate a synthetic student session on Monday 11 January 2027 at 09:00 IST. This specification describes how the future application should behave. The previews do not log anyone in, connect a mailbox, save changes to a server or send mail. [Stage 0](../architecture.md) defines the proposed data and API boundaries.

## What stays visible

Every task card and detail view needs four answers. Show a dated **source email** link, **extraction confidence**, **eligibility with its reason** and **priority with its reason**. Keep these readable without a hover, even on a phone. On a compact calendar cell or reminder, open the associated agenda entry or task for the same answers. The [screen map](01-screens.md#what-every-task-must-explain) traces each answer to the underlying records.

**Confidence is a proposed description of extraction evidence.** Stage 0 has no numeric confidence field. Use **High** when the relevant extracted fields have clear, validated support, **Limited** when support is partial or conflicting, and **Unavailable** when evidence has expired, is missing or no extraction passed validation. Never invent a percentage. A clear quote can still come from an unverified sender. Missing profile details affect eligibility independently. For instance, the research internship can clearly require zero active backlogs while the student's count remains unknown.

## Component inventory

### Navigation and mode

| Component | Content and behaviour |
|---|---|
| Sidebar and bottom navigation | Group work separately from account controls. Give the current destination a visible marker and `aria-current="page"`. Read a queue count as “Review, two pending”. Keep task detail under Tasks. |
| Top bar | Keep the mode visible with a path to reminders and account controls. Give the notifications control an accessible unread count. When the count is unknown, omit the number. |
| Mode banner | Persist **Demo · Synthetic emails** and a simulated date throughout demo navigation. Mark synthetic sources individually. In a real session show **Live Gmail** only for an active connection. Otherwise name the disconnected or reconnect state. Never let a demo request OAuth. |
| Search and filters | Label the search scope as loaded tasks. Preserve the query and active filters on return from detail. Support clearing one filter or all filters. A page count applies only to loaded records unless the server supplies a total. |

### Tasks and decisions

| Component | Content and behaviour |
|---|---|
| Task card | Lead with action, kind and confirmed timing. Include the four answers above. Make the title a link. Keep any completion button and source link outside it. Completion records the student's decision and never submits an application. |
| Status badges | Pair short text with a distinct shape or icon. Keep progress, notice cancellation, eligibility and review independent. A completed item can later be cancelled by its organizer. |
| Eligibility panel | Pair every condition with the profile value and outcome. Use **Eligible**, **Not eligible**, **Insufficient information** or **Not applicable**. Show failed and unknown rules together. Offer “Update profile” for gaps. A blank backlog count stays unknown. |
| Priority explanation | Present the server's priority and reason. Preserve date-only values, show a zone for exact times and use “Unranked · date unclear” for ambiguous timing. A possible extension cannot displace a confirmed deadline. |
| Confidence indicator | Pair High, Limited or Unavailable with a short explanation. Make evidence accessible by keyboard and touch. A student correction gets a separate “Edited by you” label. |
| Source-email panel | Show permitted metadata and escaped, short excerpts. Use “Excerpt expired” when needed. Keep the task accessible. Synthetic subject lines are illustrative. Never reconstruct a full email from an excerpt or execute a link embedded in it. |
| Revision timeline | Show date, actor, changed field, previous value, new value and reason. Separate pending proposals from saved revisions. A confirmed D17 extension updates registration alone. The 16 Jan test stays in place. |
| Review card | Name the uncertain field first. Compare current and proposed values with quotes. Offer only resolutions permitted for that item. Use confirm, separate or reject for a match, correct for a task, and retry or ignore for a failed import. After success, refresh the count and move focus to the next item or queue heading. |
| Calendar and agenda | Identify today separately from the selected date. Show a labelled month and day counts. Selecting a day reveals a dated agenda with links to tasks. Keep unclear dates in review. Show a date-only deadline without an invented hour. |

### Accounts, communication and feedback

| Component | Content and behaviour |
|---|---|
| Account card | Show source, access level, connection status, sync coverage, truncation and last success. During a sync, show progress in place of a second sync action. Separate disconnect from permanent deletion. A second mailbox is a future concept under the current one-account limit. |
| Email assistant | Distinguish source excerpt, summary and editable reply draft. An explicit copy action transfers only the draft text. Offer manual selection if copying fails. Keep edits temporary. There is no send action, Gmail draft write or Stage 0 generation endpoint. |
| Notification row | Show reminder type, due time, linked task and read status. Mark read independently of completion. Omit reminders for cancelled, superseded or unresolved items. |
| Forms | Keep labels above controls and units beside numeric fields. Explain why optional facts matter. Show the allowed range and describe the fix inline. Preserve valid entries on recoverable errors. Never prefill credentials in a mockup. |
| Loading, empty and error panels | Reserve the component's space while loading. Pair a skeleton with a short progress announcement. For empty data, explain the cause and offer a next step. For errors, identify what failed and what remains available. |
| Toasts | Use a short, polite confirmation such as “Reminder marked read”. Keep important outcomes in the page. Avoid focus changes and time-limited decisions. |
| Dialogs | Name the subject, consequence and final action. For deletion, distinguish mailbox data from the entire ADAP account. Explain that Gmail remains untouched. Start on Cancel, contain keyboard focus, support Escape and restore focus on close. Require recent authentication for real deletion. |

## Four states per screen

Use these states at the smallest affected region. An unavailable request cannot establish a zero count. Keep previously loaded content with a stale label only while it belongs to the same active session. **Needs review** is a student decision, distinct from a sync problem or a form error.

| Screen | Loading | Empty | Error | Needs review |
|---|---|---|---|---|
| [Login](mockups/login.html) | “Signing in…” and prevent duplicate submission. | Blank credentials. Offer registration or demo. | Generic sign-in failure and retry. | Private queue hidden until sign-in. Show pending count on arrival. |
| [Registration](mockups/register.html) | “Creating account…” | Show username and password guidance. | Identify invalid fields and keep the username. | No mailbox data yet. Direct the student to profile setup. |
| [Profile](mockups/profile.html) | Hold the form until saved values load. | Start with blank optional facts. | Identify out-of-range values, such as CGPA above 10. | Highlight the missing backlog count. Save and recheck affected tasks. |
| [Dashboard](mockups/dashboard.html) | Reserve separate task, calendar and review regions. | Offer first sync or a route to all tasks. | Keep unaffected sections and retry only the failed one. | Show two pending decisions and a link to Review. |
| [Task list](mockups/tasks.html) | Keep visible filters during refresh. | “No matches” with Clear filters, or “No tasks yet” with account setup. | Preserve the search and retry the failed page. | Show the reason on each affected task and a review filter. |
| [Task detail](mockups/task-detail.html) | Load title, evidence and history independently. | Missing excerpt or no later revisions gets an inline explanation. | Generic unavailable page for a missing task. On a version conflict, reload and compare edits. | Show 12 Jan as current and 14 Jan as pending. Link to the comparison. |
| [Review queue](mockups/review.html) | Reserve comparison space. Block resolution until loaded. | “Nothing needs review” and return to dashboard. | Keep local input and reload changed evidence before confirming. | Ask one concrete question per card. Allow leaving a decision pending. |
| [Calendar](mockups/calendar.html) | Keep the month heading and grid stable. | Show “No items on this day” with a route back to today. | Keep the chosen date and retry its window. | Link to unresolved dates outside the grid. Retain confirmed dates. |
| [Accounts](mockups/accounts.html) | Identify the active connection or sync step. | Offer first connection in live mode or the synthetic inbox in demo. | Reconnect expired access. Retry transient failures without clearing tasks. | Link partial imports to affected reviews and retain the last success time. |
| [Email assistant](mockups/assistant.html) | Keep the source visible while preparing a summary. | Ask the student to select a source. | Explain unavailable evidence. Preserve any text already typed. | Flag uncertain facts. Omit the proposed date from a factual draft until confirmed. |
| [Notifications](mockups/notifications.html) | Keep the unread count unknown until loaded. | “No reminders due” with a preferences link. | Restore unread status when marking read fails. | Point to the queue separately. Never create a reminder from an uncertain date. |
| [Settings](mockups/settings.html) | Wait for saved preferences before enabling changes. | Explain optional reminder defaults and consent. | Retain edits and allow retry. | Link to missing profile facts. A reminder time cannot resolve a deadline. |

[Screen gallery](mockups/index.html) and [state examples](mockups/states.html) are static presentation aids. They require no session, loading request or queue. The latter demonstrates all four states.

## Responsive layout

- **900 px and wider** — Use a 224 px white sidebar and sticky top bar. Give the main task or decision most of the width. Stack supporting panels whenever the available space would clip reasons.
- **720–899 px** — Replace the sidebar with bottom navigation for Home, Tasks, Review, Calendar and More. Keep additional destinations in More. Use two columns only where both remain readable.
- **Below 720 px** — Use a single column and 16 px side gutters. Stack comparisons in current-then-proposed order. Wrap filters and action groups. Pair the compact month with an agenda below it. Keep explanations available without hover.
- **At every width** — Reserve space for fixed controls and the device safe area. Keep the focused field visible above the keyboard. Allow long titles, quotes and validation text to wrap. Check for horizontal overflow at 320 CSS px.

## Accessibility checks

Use [WCAG 2.2 AA](https://www.w3.org/TR/WCAG22/) as the acceptance target. A colour check alone cannot establish full conformance.

1. Provide a skip link, named navigation, one main heading and logical heading levels. Keep keyboard order aligned with reading order. Use links for navigation and buttons for actions.
2. Test Tab and Shift+Tab in both directions, Enter on links, Enter or Space on buttons, and Escape on overlays. Give each focusable control a visible, unobscured focus ring. Focus the page heading after a client-side route change.
3. Give calendar dates full spoken names and counts. For an interactive grid, arrow keys move by day or week, Enter selects a day, and month changes announce the new heading. Offer agenda links as another path.
4. Associate every label, hint and error with its field. Focus the first invalid control after a failed submission. Name icon-only controls and hide decorative SVGs from assistive technology. Allow password managers and paste in the future sign-in form.
5. Announce loading and success politely, urgent failures once. Mark busy regions with `aria-busy`. Hide decorative skeletons from screen readers. Respect reduced-motion preferences.
6. Meet 4.5:1 contrast for normal text, 3:1 for large text and 3:1 for essential control boundaries, icons and focus cues. Check hover and selected states too. Give touch actions 44 × 44 CSS px where practical. Keep compact controls at least 24 × 24 CSS px.
7. Try 200% text enlargement, a narrow phone, landscape and keyboard-only use. Verify that the mode, dates, review reasons and destructive-action warnings remain readable and accessible.
