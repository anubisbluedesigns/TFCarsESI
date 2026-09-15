# Twin Falls Cars ESI

Anonymous, digital employee satisfaction survey for Twin Falls Subaru and
Twin Falls Chevrolet, plus a leadership dashboard with AI-generated theme
analysis. Replaces the paper "ANONYMOUS EMPLOYEE SURVEY" form.

Runs as a standalone Streamlit app because it needs Google sign-in for every
employee, not accounts on some other identity system. Supabase (Postgres)
is used as the database, in its own dedicated project separate from the
Service BDC call queue's Supabase project.

## How anonymity works

Signing in with Google identifies who is allowed to take the survey and
proves they haven't already taken it this cycle, but that identity never
reaches the response data:

- `SUBMISSION_GATE` stores only a salted one-way hash of the email plus the
  cycle id. Its only job is answering "has this person already submitted."
- `RESPONSES` stores dealership, department, scores, and free text. No
  email, no hash, no shared key with `SUBMISSION_GATE`.
- `DEPARTMENT_TALLY` is a running count per store/department, for nudging
  non-responders. It never stores who specifically has or hasn't submitted.

Closing the browser before submitting loses that attempt entirely and
leaves no gate row behind, so the person can sign in and start over next
time. Once submitted, an answer is final: there is no edit or resubmit path
by design.

## One-time setup

### 1. Supabase

1. Create a new Supabase project (its own project, separate from the call
   queue's) at supabase.com/dashboard.
2. Open the SQL Editor and run `sql/schema.sql`, it creates the `esi`
   schema, all six tables, and seeds `christian@twinfallscars.com` and
   `rob@twinfallscars.com` as admins on both stores.
3. Go to Project Settings -> Database -> Connection string -> URI. Copy it,
   this is your `database_url` for secrets. Percent-encode any `$`, `%`, or
   `+` in the password (`$` -> `%24`, `%` -> `%25`, `+` -> `%2B`).

To add more dashboard viewers or admins later, insert rows directly into
`esi.access` from the SQL Editor, e.g.:

```sql
INSERT INTO esi.access (email, role, store) VALUES ('gm@twinfallscars.com', 'viewer', 'subaru');
```

### 2. Google OAuth (project "ESI-2026")

1. In Google Cloud Console, create a new project named `ESI-2026`.
2. Configure the OAuth consent screen: Internal (if your Workspace allows
   it) or External with the user type restricted, and add
   `twinfallscars.com` under authorized domains.
3. Create OAuth 2.0 credentials of type "Web application."
4. Add an authorized redirect URI: `https://tfcars-esi.streamlit.app/oauth2callback`
5. Note the client ID and client secret.

### 3. Anthropic API key

Used only for the synopsis generation step. Create a key in the Anthropic
console.

### 4. Secrets

Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and
fill in real values (Supabase connection string, Google OAuth client
id/secret, a random `cookie_secret`, a random `email_salt`, and the
Anthropic key). Never commit this file, it's already in `.gitignore`.

Generate random values with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

### 5. Run locally

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

### 6. Deploy to Streamlit Community Cloud

1. Push this folder to a private GitHub repo.
2. On share.streamlit.io, create a new app pointing at `streamlit_app.py`.
3. Paste the contents of your local `secrets.toml` into the app's Settings
   -> Secrets.
4. Once deployed, copy the app's URL and make sure it matches the redirect
   URI you set in step 2 above (update it in Google Cloud if the URL
   differs from what you guessed).

## Running a survey cycle

1. Sign in as an admin, go to Admin, and open a new cycle with a label and
   date range.
2. Employees sign in and take the survey (Survey tab) any time during that
   window.
3. Admin closes the cycle (automatically once the end date passes, or
   manually from the Admin page).
4. From the Admin page, generate the synopsis for each store. View results
   on the Dashboard page, department heads and the GM see whichever
   store(s) they're granted in `esi.access`.
5. Use your browser's print function on the Dashboard page for a clean,
   printable copy, Streamlit's own chrome is hidden automatically when
   printing.

## Project layout

```
streamlit_app.py     Entry point: login gate, role check, navigation
lib/
  db.py              Supabase (Postgres) connection helpers
  security.py        Email hashing, domain check
  queries.py         All SQL
  synopsis.py         Claude-based theme/sentiment/flagged-comment generation
views/
  survey.py          Employee survey form
  dashboard.py       Leadership dashboard
  admin.py           Cycle management + synopsis regeneration
sql/
  schema.sql         Postgres DDL + admin seed rows, run in Supabase's SQL Editor
```
