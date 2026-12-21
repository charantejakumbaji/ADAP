# Milestone 1 · How we built the first working feature

**Goal** — A student can create an account, sign in, save a private profile and return to it later.

1. **Start with the student journey.** We read the screen designs and chose one complete path from registration to an empty dashboard.
2. **Set up the project.** React owns the screens. FastAPI owns permissions and validation. Each has its own dependencies and can run separately.
3. **Design the data.** We separated the student, sign-in method, profile and preferences into four tables. One student ID connects them.
4. **Create the tables safely.** Alembic records the database change in a numbered file. We applied it to a development branch on Neon.
5. **Build sign-in.** We hashed passwords with Argon2id and added Google identity login. The browser carries private session cookies. Demo login supplies a temporary synthetic profile.
6. **Connect the form.** The API identifies the signed-in student and validates edits. The interface asks for college, department and study year before showing the dashboard. Unknown marks and backlogs stay blank.
7. **Test the whole path.** We tested duplicate emails, incorrect passwords, session renewal, form errors and two students trying to access the same profile. Tests use temporary SQLite databases.
8. **Document and commit.** The [README](../README.md) explains setup. The [API guide](api.md) shows how the two apps communicate. Git records the working milestone.

**Mentor demo** — Register → save your profile → edit it → sign out → sign back in. Then try Demo login and point out its banner. Google sign-in identifies the student. Reading Gmail requires separate permission in Milestone 2.
