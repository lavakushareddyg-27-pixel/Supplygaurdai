# Windows integration profile

The project-local stack uses a PostgreSQL cluster on 127.0.0.1 port 55432. SupplyGuard connects as sg_app to supplyguard. n8n uses a separate login and database called sg_n8n. The app, API and n8n listen on loopback ports 3000, 8002 and 5678 respectively. No Windows service or Docker engine is required.

## Run the configured workspace

From the repository root in PowerShell, run `.\.venv\Scripts\python.exe -m automation.start` and keep the terminal open. The PowerShell launcher chooses this profile when the setup marker exists. Stop the earlier instance before starting another. Use Ctrl+C to stop the web services. To stop the private PostgreSQL cluster after all clients exit, use the following command.

```powershell
& .\work\pg-runtime\node_modules\@embedded-postgres\windows-x64\native\bin\pg_ctl.exe -D .\data\.demo\stack\pgdata -m fast -w stop
```

- [SupplyGuard](http://127.0.0.1:3000/login) uses existing account credentials. Sign in again after switching databases. Sessions are excluded from the import.
- [Agent Activity](http://127.0.0.1:3000/agent-activity) shows the active database, a Groq probe and the most recent successful job requests for the current API process. Refresh after a scheduled run. Manual sync does not advance the scheduler timestamps.
- [n8n](http://127.0.0.1:5678) uses the local owner email `owner@supplyguard.example.com`. Its generated password is in the private file `data/.demo/stack/n8n-owner.txt`. Open it locally only. The encryption key, service token and database passwords in `data/.demo/stack/local.json` must stay private. Preserve these when backing up the databases. The project root .env supplies Groq to FastAPI only.
- The workflows run every five minutes while n8n is running. Intake records current fingerprints. Notification publishes a single internal alert for an approved, current review. If notification runs first, the next cycle handles newly captured cases. No email, supplier request or purchase is sent.

## Reproduce on a fresh Windows workspace

Install the project requirements, Node.js and frontend dependencies first. Use the repository root and an initialized, migrated SQLite demo. Do not use an existing nonempty PostgreSQL destination for the copy.

```powershell
npm.cmd install --prefix work/pg-runtime @embedded-postgres/windows-x64@17.12.0-beta.19 --ignore-scripts --no-audit --no-fund
npm.cmd install --prefix work/n8n-local n8n@2.50.9 --legacy-peer-deps --ignore-scripts --no-audit --no-fund
.\.venv\Scripts\python.exe -m automation.local_stack
.\.venv\Scripts\python.exe -m automation.copy_sqlite
.\.venv\Scripts\python.exe -m automation.n8n_local
$env:NEXT_PUBLIC_API_BASE_URL = 'http://127.0.0.1:8002'
npm.cmd --prefix frontend run build
```

Initialization uses SCRAM authentication and a project-private data directory. The copy checks migration versions, inserts in foreign key order, resets identity sequences and compares every imported row before commit. The SQLite file remains a snapshot. Changes in PostgreSQL are independent. The old profile is available via `.\Start-SupplyGuard.ps1 -SQLite` after stopping the integrated services. Avoid switching profiles while editing data.

The local n8n installation skips native lifecycle builds for unused integrations such as Kafka. The supplied workflows use the scheduler, manual trigger and authenticated HTTP Request nodes. Import overwrites the two managed workflow IDs. Export any local customizations before reprovisioning. Never commit credential exports.

This is a local Windows demo. The n8n runtime warns that the npm distribution and internal task runner are deprecated. Its optional Python task runner is unavailable. These flows require no Python Code node. FastAPI runs separately in the project virtual environment. Before a hosted deployment use a supported isolated n8n deployment, external secrets and a tested PostgreSQL backup and restore process.

## Rehearse the live test

Run only with the web services stopped, PostgreSQL running, a current production frontend build for port 8002, an installed Chrome browser and a configured Groq key. The test calls Groq using synthetic text and may consume quota. n8n stores the workflow execution history in its own database. The test creates a randomly named PostgreSQL application database, runs migrations, seeds synthetic fixtures, launches the browser and removes only its test database on exit.

```powershell
npm.cmd install --prefix work/frontend-smoke playwright-core@1.66.0 --no-audit --no-fund
.\.venv\Scripts\python.exe -m automation.verify_stack
```

For API tests, set SUPPLYGUARD_TEST_POSTGRES to a dedicated PostgreSQL test URL in the test process. The catalog client uses a new random schema for each test and removes it afterwards. SQLite-specific database and legacy migration tests still use temporary SQLite files. Without the variable the regular test suite uses SQLite throughout.

After restarting, allow one full five-minute interval for the first scheduled intake and notification runs. Check Executions in n8n and refresh Agent Activity. Successful runs with no new records are expected for unchanged or unapproved signals. The isolated browser test creates test approvals only in its temporary database.

If Windows suspends the machine, some scheduled runs can be missed. After resuming, check the latest success times in Agent Activity. Use **Sync signals** if a buyer needs an immediate refresh. Both operations safely handle repeat execution.
