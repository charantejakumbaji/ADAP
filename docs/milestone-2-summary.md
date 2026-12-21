# Milestone 2 · From an inbox to normalized emails

**Goal** — A student can connect several inboxes, import recent emails and control what ADAP retains from each mailbox.

1. **Check the starting point.** Run the Milestone 1 backend and frontend suites and build before extending the app.
2. **Separate sign-in and Gmail permission.** Sign-in identifies the student. Gmail consent gives the app read-only access to a chosen mailbox. Each connection belongs to the signed-in student and can be managed separately.
3. **Give every source a common shape.** `BaseConnector` is the interface for sources. The Gmail and synthetic adapters both produce `CommunicationItem`, so future features can use a consistent message format.
4. **Import email in the background.** The first run scans a bounded recent window. The next run uses a Gmail history cursor, which is a bookmark for changes. Store a run result so students can see progress, failures and retry options.
5. **Keep the smallest useful record.** Store a short plain-text excerpt and selected metadata. Encrypt refresh tokens and limit each query to the owning student. A database constraint blocks a second import of the same mailbox message ID. Matching two separately sent announcements belongs to later task logic.
6. **Let students control their data.** A student can sync, reconnect, disconnect while keeping imported data, or delete that inbox and its imported records.
7. **Test with synthetic mail.** The same UI and import pipeline work with demo login. Fixtures cover deadlines, eligibility details, updates, cancellations, repeated mail and instructions embedded in an untrusted message.

**Mentor demo** — Open Connected accounts in demo mode, add a synthetic mailbox, sync it, and show the history and synthetic messages. Repeat the sync, then compare disconnecting with deleting imported data. [Run guide](../README.md)

**Next handoff** — `CommunicationItem` is the input for a future structured AI extraction step. The availability of source text is evidence for a candidate. The student’s eligibility, relevance and urgency remain separate decisions.
