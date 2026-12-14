# Local operation and recovery

For the configured PostgreSQL and n8n workspace, follow the [Windows stack guide](windows-stack.md). The instructions below cover standalone SQLite use and manual n8n imports.

## Start the demo

Run these commands from the project root in PowerShell. Stop any previous instance on ports 3000 and 8002 before restarting. The launcher checks ports, starts FastAPI on loopback and points Next.js at the same backend. Use one backend per browser session. With the default temporary JWT secret, changing processes requires signing in again.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m backend.llm.configure
.\Start-SupplyGuard.ps1
```

Skip the configuration command and use `-LocalOnly` for an offline demo. If script execution is restricted, run the two services in separate terminals from the repository root.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8002
```

```powershell
$env:NEXT_PUBLIC_API_BASE_URL = 'http://127.0.0.1:8002'
npm.cmd --prefix frontend run dev -- --hostname 127.0.0.1 --port 3000
```

## Verify Groq

Use a fresh key from the [Groq console](https://console.groq.com/keys). Revoke keys shared in chat. The masked setup command sends a fixed connection check without business data and saves the key only after a successful completion. The project-root .env is ignored by Git and contains plaintext secrets. Keep it private. Never put keys in frontend settings or screenshots.

Only local mode reads GROQ_API_KEY, GROQ_MODEL and SUPPLYGUARD_AUTOMATION_TOKEN from this file. Process variables take precedence. File-based key rotation takes effect on the next call. Restart after changing the model, automation token or process variables. Production reads secrets from the process environment only.

1. Open [Agent Activity](http://127.0.0.1:3000/agent-activity) as a manager or administrator. Click **Test Groq**. Key presence alone cannot establish connectivity.
2. For a missing key check the project folder and local-only mode. For rejected credentials rotate the key. Check project access for authorization failures. For a rate limit, pause and retry. For a model error verify GROQ_MODEL and restart. Inspect the provider status on timeouts.
3. In an authorized test database, run a fresh analysis and inspect each provider label. Triage uses rules. A review can fall back when an output fails the application's content checks. Stored reviews retain their original provider and are reused for identical evidence.

## Internal automation

**Sync signals** on Agent Activity or administrator Settings runs both operations on demand. Intake records a unique fingerprint for each current signal. The notification job matches the fingerprint against current evidence and an approved disruption review with a human reviewer. It posts one internal notification, recording the review and time. Managers can expand the latest 50 entries. Changed evidence marks older posts historical. No supplier communication, orders, approvals or stock movements occur through these jobs.

### Optional n8n setup

1. Generate a random machine token of at least 32 characters in a password manager. Store it as SUPPLYGUARD_AUTOMATION_TOKEN in the local backend .env and restart. Jobs remain disabled without it.
2. Import [intake](../automation/intake.json) and [notification](../automation/notify.json) into n8n. Both templates are inactive. Assign an HTTP Header Auth credential with header name `Authorization` and value `Bearer <machine token>` in each HTTP node. Keep secrets out of workflow exports. The token can invoke the two jobs only.
3. The URLs target a native n8n process on the same machine. For a separate deployment use an authenticated private HTTPS route to the backend. Loopback inside a container refers to the container itself.
4. Run intake twice. The second run should report zero new captures on unchanged data. Run notify before and after approving a synthetic review in an isolated database. Check the manager inbox and repeat notify. The second delivery count should be zero.
5. Enable the schedules only after verification. Each runs every five minutes with at most three attempts, three seconds apart. If notify runs before intake, the next cycle picks up eligible reviews. A 401 indicates credential mismatch, a 503 indicates disabled jobs. Check n8n execution history for outages and rerun safely after recovery. The app's n8n access label reports backend configuration only.

## Release checks and recovery

Run `.\.venv\Scripts\python.exe -m pytest backend/tests -q`, then `npm.cmd --prefix frontend run lint`, `npm.cmd --prefix frontend run typecheck` and `npm.cmd --prefix frontend run build`. Set NEXT_PUBLIC_API_BASE_URL before building. Check [health](http://127.0.0.1:8002/api/v1/health), sign in and follow the [walkthrough](demo-walkthrough.md).

Before migrations take an SQLite online backup or a PostgreSQL database backup. Keep backups private. For SQLite recovery stop writers, preserve the current database and any WAL files, and restore the backup to a fresh path. Point DATABASE_URL to that copy, check integrity and foreign keys, compare record counts and apply the matching migration revision before cutover. Never downgrade the live database to rehearse recovery. Migration 0009 adds signal_intake. Downgrading it removes notification history.

External delivery requires an explicit recipient and a separate approval policy. The local jobs deliver notifications to the internal inbox only.
