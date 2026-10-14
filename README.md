# Arby 👨‍🍳

Arby is more than just a meal planner; it's an intelligent kitchen orchestrator designed to manage your recipes, inventory, and cooking schedule. By combining the power of Large Language Models (LLMs) with local inventory tracking, Arby helps you reduce food waste and eat better with minimal effort.

---

## 🚀 Vision & Vibe
Arby aims to be the "Sous Chef" in your pocket. It understands the context of your kitchen—what's in your pantry, what you've cooked before, and even your personal recipe library—to generate plans that actually make sense for you.

## 🛠 Features
- **Intelligent Meal Planning**: Generates multi-day plans based on your inventory and preferences.
- **Inventory Management**: Smart parsing of groceries using natural language. No more "I forgot I already had that."
- **Cookbook Ingestion**: Import your existing recipes (even from PDFs) into your local library.
- **Reviewed AI Changes**: Chat and meal generation propose changes for approval, with undo available until the next kitchen edit.
- **Flexible Options**: Choose your "AI Chef" from various providers (Gemini, OpenAI, Anthropic, xAI).
- **Plan Customization**: Set specific dietary rules, family sizes, and cooking styles.

---

## 🧠 Core Concepts

### The Two Chefs Architecture
Arby uses a specialized dual-model approach to ensure high efficiency and creativity:
- **👨‍🍳 Head Chef (Brain)**: Handled by powerful models (like Gemini 1.5 Pro or GPT-4o). This chef handles the creative logic—meal planning, recipe generation, and deep context analysis.
- **🧑‍🍳 Sous Chef (Utility)**: Handled by faster, lighter models (like Gemini Flash). This chef handles structured data tasks—parsing grocery lists, matching inventory items, and extracting data from text.

### Data Context
Arby "learns" your kitchen through:
1. **Pantry Inventory**: Real-time tracking of ingredients and quantities.
2. **Recipe Library**: Your personal collection of recipes and PDF cookbooks.
3. **Meal History**: Tracking what you've cooked to avoid repetition.
4. **Vibe Prompt**: A customizable markdown file (`vibe_prompt.md`) that guides Arby's personality and tone.

---

## 📦 Installation & Setup

### 1. Prerequisites
- **Python 3.10+**
- **Pip** (Python package manager)
- **Git**

### 2. Clone the Repository
```bash
git clone https://github.com/alexisfortini/arby.git
cd arby
```

### 3. Setup Virtual Environment
```bash
python3 -m venv venv
source venv/bin/activate  # On Mac/Linux
# OR
# source ../.venv/bin/activate (if your venv is in a parent directory)
```

### 4. Initialize Local Data
Arby requires a specific JSON folder structure to save your private data. Run this script to generate the required folder structure and default config files:
```bash
python3 app/scripts/init_state.py
```

### 5. Configure Environment Variables
Copy the template file to create your own configuration:
```bash
cp .env.example .env
```
Open `.env` and fill in:
- PDF libraries default to each account’s `state/users/<id>/recipes` folder. `PDF_FOLDER` is used only with an explicit `ARBY_ALLOW_SHARED_PDFS=true` opt-in for a trusted local installation.
- `EMAIL_SENDER`, `EMAIL_PASSWORD`, and `ARBY_PUBLIC_URL`: Configure account recovery email. Set `SMTP_HOST` and `SMTP_PORT` if needed; defaults use Gmail SMTP over SSL.
- Enter provider keys in **Settings → Models**. Environment key references are disabled by default; a trusted local installation can opt in with `ARBY_ALLOW_ENV_KEYS=true`.

### 6. Install Dependencies
```bash
pip install -r requirements.txt
```

---

## ⚡️ How to Use

### Starting the Server
Launch the application using the runner script:
```bash
./run_arby.sh
```
The web interface is available at `http://127.0.0.1:5005`.

On Windows, after installing dependencies into `.venv`:
```powershell
.\.venv\Scripts\python.exe -m app.web.server
```
For an iPhone on the same router, use the desktop’s LAN IP and port 5005. The host must listen on the LAN interface and Windows Firewall must allow that port on your trusted private network.

### Account recovery
Passwords are hashed and cannot be retrieved. **Forgot password?** sends a single-use recovery link when mail is configured. A local administrator can create a recovery link without choosing the user’s new password:
```powershell
.\.venv\Scripts\python.exe app/scripts/recover_account.py account@example.com
```
The link expires in 30 minutes. Password changes revoke existing sessions. Keep reset links private.

### Local security configuration

- Development creates a random, persistent session key in ignored `state/.session-secret`.
- Production requires a unique `FLASK_SECRET`. Set `ARBY_HTTPS=true` behind HTTPS to enable Secure cookies and HSTS.
- `.dockerignore` excludes `.env`, local state, caches, credentials, and logs from images.
- Custom AI endpoints require an explicit key; a custom URL does not inherit your OpenAI key.
- Account provider credentials live in private database documents. Recovery SMTP credentials are additionally encrypted using the server session secret. Protect database access, the session secret, and private legacy backups.


### Guided Walkthrough
1. **Pantry First**: Go to the **Pantry** tab and add your current staples. Try natural language like "I have 500g of spaghetti, a jar of pesto, and 3 chicken breasts."
2. **Set the Mood**: Use the **Ideas** page to tell Arby what you're craving (e.g., "Healthy Mediterranean for the next 3 days").
3. **Generate Plan**: Click **Plan Meals** on Home or **Plan with AI** on Calendar. Choose your model, dates, duration, and breakfast/lunch/dinner selection. Existing meals are preserved unless you explicitly enable replacement.
4. **Review & Cook**: Generated plans open in the chat workspace. Inspect or edit the meal cards, then apply the proposal. Use **Grocery List** for shopping and **Cooking Mode** for saved ingredient and step checklists.

### Navigation Overview
- **🏠 Dashboard**: Your next uncompleted calendar meal, quick links, and planning controls. Empty calendars show a scheduling prompt.
- **📅 Calendar**: View and edit past and future meals. Manual planning controls choose dates and duration; automatic scheduling is not configured.
- **🥕 Pantry**: Manage inventory and add items via camera or text.
- **📚 Library**: Your searchable cookbook, including imported PDF recipes.
- **⚙️ Settings**: Manage API keys, select default models, and set long-term preferences.

---

## 🔒 Security & Privacy
- **Local First**: Local installations keep data in the `state/` folder; the hosted app uses its private Firestore database and Cloud Storage bucket.
- **Credentials**: Passwords use Werkzeug password hashes. Provider keys are stored in ignored account preferences or explicit local environment references. They are excluded from kitchen exports.
- **Git Protection**: The `.gitignore` file is pre-configured to ignore `.env`, `state/`, and logs.

---

## Workspace controls

- **Ask Arby** opens a dedicated chat workspace with conversation history, focus view, model/context selection, draft preservation, export, and editable proposals. Nothing in the new chat flow is applied without review.
- **Full screen** expands chat inside the app on desktop and phones; use the exit button or Escape to return to navigation.
- **AI recipe edits** let you choose a model, compare previous values, apply selected fields, and undo before saving. Concurrent edits are confirmed before replacement. Manual saves keep errors and drafts in the editor, support Ctrl/Cmd+S, and offer Save as a copy for existing recipes.
- **Recipe editor** supports manual and AI drafts, custom categories, servings, times, tags, notes, photos, revision history, duplicate, JSON import/export, and recovery of the last 100 deleted recipes.
- **Settings → Data** contains household/default servings and kitchen exports. Exports do not include passwords, API keys, SMTP credentials, or image/PDF files. Kitchen backup restoration is available in **Backups & restore**, with a preview and a safety copy before replacement.
- **Settings → Account** supports current-password checks for sensitive changes and signing out other devices.
- Grocery and cooking checklists are stored per account. Item keys incorporate content to avoid checking a different ingredient after a recipe edit.
- Named kitchen documents use SQLite transactions locally and Firestore transactions on Cloud Run. Related writes are committed together with conflict checks. Uploaded files remain in the existing filesystem or bucket.

### Recipe, planning, and household tools

- Recipe servings scale recognizable ingredient quantities, including fractions and ranges. Unit conversion supports US volume measures and mass conversions. Unclear quantities are flagged; cooking times and instructions need human review. Volume is never converted to weight.
- **Library → Import link, photo, or text** opens an editable draft. Links use public Recipe JSON-LD. Text and photo extraction use the selected AI provider and require a configured key and a compatible model.
- **Calendar → Planning tools** supports 1–12 named meal slots, snacks, leftovers, daily/weekly/fortnightly repeats (up to 52 occurrences), and reusable weekly templates. Occupied slots are protected unless replacement is explicitly selected. Leftovers are excluded from shopping ingredients.
- **Manage kitchens** provides account-bound invitations expiring after 24 hours, editor/viewer roles, immediate revocation, and switching between personal and shared kitchens. Recipes, pantry, calendar, shopping, and ideas are shared. Credentials and conversations remain personal.
- **Settings → Passkeys & recovery** supports device passkeys with user verification and single-use server challenges. New passkeys and removals require the current password. HTTPS is required outside localhost. Set `ARBY_PUBLIC_URL` to the canonical origin; passkeys created on it do not work on temporary revision URLs.
- **Admin → Recovery email** (`/admin/recovery-email`) lets the configured `ARBY_OWNER_ID` or a signed-in server administrator manage the sender, separate SMTP username, hostname, port, encrypted credential, and enable/disable control. Saving or checking the connection requires the owner’s current password or `ADMIN_PASSWORD`. The connection check authenticates over TLS without sending mail; inbox delivery is not verified. Port 465 uses TLS, port 587 requires STARTTLS. Existing environment mail settings remain supported, including optional `SMTP_USERNAME`. Delivery needs a working mailbox or SMTP service; Arby does not create or purchase one. The owner can sign in to the admin portal with their Arby account password; other server administrators use `ADMIN_PASSWORD`.
- **Settings → Backups & restore** keeps ten kitchen snapshots, with a daily snapshot before ordinary kitchen edits. Restore previews show the sections being replaced, reject changes since preview, and make a safety snapshot. Portable snapshots exclude credentials, private chats, and uploaded media. Firestore additionally has seven-day point-in-time recovery in the hosted deployment.

### Sign-in reliability

**Remember me for 90 days** applies to password and passkey sign-in. The persistent login and session cookies use HTTPS, HttpOnly, and SameSite=Lax in production. Leaving the option unchecked clears any previous remembered login. Signing out removes both cookies; password changes and session revocation invalidate older account tokens. Clearing browser data or using a private browsing session can end sign-in sooner.

Dashboard document reads are cached only within the current request and invalidated on writes. Each new request reloads current account permissions. Model selection reads its configuration once, and logical database paths do not inspect the remote media filesystem.

Run the isolated regression checks with `python -m unittest discover -s tests -p test_signin.py -v`. They use disposable account fixtures and in-memory documents. `python -m app.scripts.profile_dashboard` is a server-side diagnostic for an authorized runtime configured with `ARBY_OWNER_ID`: it renders the owner's dashboard twice, refuses document writes, and reports timings/counts without account contents.

### Cloud release (v1.0.20)

`deploy.ps1` on Windows and `deploy.sh` on macOS/Linux build a versioned image and stage a revision before switching traffic. Build uploads exclude local state, secrets, logs, and tool configuration. Provision `arby-flask-secret` in Secret Manager and grant the runtime identity access to that secret. Configure Firestore database `arby` in `us-central1` with deletion protection and point-in-time recovery. The existing bucket stores media and private release backups.

For the first database migration, use `deploy.ps1 -StageOnly -MigrationWindow`, switch traffic to that read-only revision, allow the old revision's request timeout to elapse, and run `python -m app.scripts.migrate_cloud_state --project PROJECT --bucket BUCKET` with an authorized cloud identity. The migration copies legacy objects to a private release backup, imports only absent database documents, and compares the restored content. It never uploads local account state or replaces existing database documents. Then stage the same image with `ARBY_MIGRATING=false`, check health/login, and switch traffic to that exact revision. Keep the legacy backup for recovery; do not route traffic to the old JSON-only app after database writes begin.

Cloud configuration: `ARBY_DATABASE=firestore`, `ARBY_FIRESTORE_DATABASE=arby`, `ARBY_STATE_BUCKET`, `ARBY_STATE_ROOT=/app/state`, `ARBY_HTTPS=true`, `ARBY_PUBLIC_URL`, and `ARBY_OWNER_ID`. Local installations default to `state/arby.sqlite3`, with legacy JSON files read until migrated. Do not edit legacy JSON to change data already stored in the database.

### Remaining integration checks

Voice mode and unattended scheduling remain future work. Passkey enrollment requires the user's device; live AI extraction needs an appropriate provider model, and email delivery needs a valid mailbox. Dependency versions are pinned to the installed release versions; browser CDN assets still need a separate packaging review. File uploads are outside database transactions, so an interrupted upload may leave an unused media object.

## 🛠 Troubleshooting
- **Missing State Files**: If the server errors on startup, ensure you've run `python3 app/scripts/init_state.py`.
- **API Errors**: Check your settings page connectivity status. Ensure your system environment variables are exported correctly using the `export` keyword (e.g., `export GEMINI_API_KEY="..."`).
- **Path Issues**: Ensure `PDF_FOLDER` in `.env` is an absolute path.

---

## 🤝 Contributing
Contributions are welcome! Whether it's a bug fix, a new feature, or better aesthetics, feel free to open a Pull Request.

---

*Arby Agent v1.0.7 • Crafted for better kitchens.*
