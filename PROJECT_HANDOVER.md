# SupplyGuard AI — Project Handover

**Handover date:** 14 December 2026  
**Student:** Gavva Lavakusha  
**Registration number:** 230200012  
**Guide:** Kartavya Sathish Sonar  
**Project title:** SupplyGuard AI — Multi-Agent Supply Chain Disruption Manager

This document records the current repository state for the next AI model. It is based on the checked-in documentation, current source tree, implementation reports, local PostgreSQL/n8n verification logs and current runtime checks. It does not include credentials or private demo passwords.

## 1. Project purpose and academic requirements

SupplyGuard AI helps procurement teams detect supply-chain exceptions, gather supporting evidence, compare mitigation options and record a human-reviewed next action.

Academic deliverables already prepared or expected:

- CDS421 mini-project report using the Sai University report template.
- A3 project-expo infographic showing the title, objectives, methodology/system architecture, technologies, features and outcomes.
- An 8–10 slide presentation for the project expo. A 9-slide PowerPoint exists at `outputs/presentation/SupplyGuard-AI-Project-Presentation.pptx`.
- Student and guide details above. Declaration city/date were intentionally left blank in the report for later signing.
- Claims must distinguish genuine historical SCMS data from synthetic operational demo records and must not claim unverified production performance.

## 2. Final technology stack and architecture

| Layer | Current implementation |
| --- | --- |
| Frontend | Next.js 16.5.1, React 19.3.1, TypeScript 5.9.3, Tailwind CSS 4.3.5, ESLint 10 |
| API | FastAPI, Uvicorn, Pydantic validation, Swagger/OpenAPI |
| Persistence | SQLAlchemy 2, Alembic, SQLite default, PostgreSQL through `DATABASE_URL`, psycopg |
| Auth | Argon2id password hashing, expiring HS256 JWT sessions, HttpOnly cookies, role checks |
| Agents | LangGraph 1.3.3 triage, impact, recommendation and negotiation graphs |
| LLM | Groq OpenAI-compatible API, default model `openai/gpt-oss-20b`; local fallback remains available |
| RAG | Local text/PDF/DOCX extraction, BM25 passage ranking, scoped citations, optional Groq answer generation |
| Optimization | Deterministic Decimal-based supplier comparison and exact whole-unit allocation |
| Automation | n8n 2.50.9 workflows for intake and approval-gated internal notifications |
| Data/analysis | Pandas/NumPy/Matplotlib/Seaborn scripts for SCMS cleaning and EDA only |
| Local stack | Embedded PostgreSQL 17.12 on `127.0.0.1:55432`; FastAPI `8002`; frontend `3000`; n8n `5678` |

Flow: Next.js calls FastAPI. FastAPI validates and persists operational records in PostgreSQL or SQLite. Deterministic detectors identify current stock/order exceptions. LangGraph assembles evidence and invokes optional Groq guidance. RAG attaches authorized document passages. Procurement and negotiation services compare commercial constraints. A buyer approves or rejects a review. n8n may intake fingerprints and deliver one internal notification only after approval. No supplier email, purchase or stock action is automatic.

Primary architecture reference: `docs/architecture.md`.

## 3. Current repository structure

```text
.
├── AGENTS.md
├── DEVELOPMENT_PLAN.md
├── CHANGELOG.md
├── PROJECT_HANDOVER.md
├── README.md
├── .env.example
├── Start-SupplyGuard.ps1
├── alembic.ini
├── backend/
│   ├── api/          # catalog, inventory, orders, disruptions, procurement,
│   │                 # negotiations, documents, reporting, automation
│   ├── agents/       # LangGraph disruption and negotiation graphs
│   ├── auth/         # security, routes, demo provisioning
│   ├── llm/          # Groq client and configuration
│   ├── migrations/   # Alembic env and revisions 0001–0009
│   ├── ml/           # SCMS download, profile, cleaning and EDA scripts
│   ├── models/       # SQLAlchemy models
│   ├── optimization/ # deterministic sourcing optimizer
│   ├── rag/          # extraction, BM25 retrieval and citations
│   ├── schemas/      # request/response contracts
│   ├── services/     # business rules and transactions
│   ├── tests/        # backend unit/integration tests
│   ├── config.py, database.py, main.py, seed.py
│   └── requirements.txt
├── frontend/src/
│   ├── app/          # auth pages, protected workspace, API proxy routes
│   ├── components/   # shell, catalog, inventory, orders, auth components
│   └── lib/          # API, session, catalog, inventory and orders clients
├── automation/       # Windows launcher, PostgreSQL copy, n8n workflows
├── data/              # raw, processed, simulated and documents; local/private
├── docs/              # architecture, operations, Windows stack, dataset notes
├── notebooks/         # 01_data_cleaning.ipynb, 02_eda.ipynb
├── tests/             # cross-component test area
├── outputs/           # ignored reports, screenshots, expo artifacts and deck
└── work/              # ignored local databases, logs, test scripts and runtimes
```

`data/`, `work/`, local `.env`, generated screenshots and generated datasets are intentionally excluded from version control. Git is initialized on branch `main` with no commits yet.

## 4. Completed phases and implemented functionality

### Completed

- **Phase 0:** Workspace layout, Windows instructions, Git initialization, environment template, ignore rules and architecture documentation.
- **Phase 1:** FastAPI foundation, CORS, logging/error handling, Swagger, Next.js workspace shell, live health status, SQLAlchemy/Alembic schema, SQLite/PostgreSQL support and deterministic synthetic seed.
- **Phase 1 extension:** Authentication and authorization, public registration as Analyst only, Administrator/Procurement Manager/Analyst roles, session expiry/revocation, protected frontend routes.
- **Phase 1 extension:** Supplier, product, supplier-product and quotation CRUD with search/filter/sort/pagination, validation, uniqueness, soft deactivation and role permissions.
- **Phase 1 extension:** Inventory balances and transaction ledger, receipts/withdrawals/adjustments/reservations/releases, coverage/risk/stockout calculations, optimistic version checks and atomic writes.
- **Phase 1 extension:** Purchase orders, multi-line orders, Decimal totals, status lifecycle, receipts, partial delivery and inventory updates with duplicate/over-delivery protection.
- **Phase 2:** Pinned SCMS acquisition, byte/hash verification, deterministic cleaning and EDA notebooks/scripts. No ML training remains in the project.
- **Phase 3:** Deterministic disruption detection, LangGraph review workflow, Groq impact/recommendation guidance, local fallback, human decisions, agent activity and document retrieval.
- **Phase 4:** Alternative supplier sourcing, procurement optimization, supplier negotiation drafts, analytics, reports and CSV export.
- **Phase 5 implementation:** PostgreSQL Windows profile, n8n intake/notification templates, deduplicated signal intake, approval-gated internal notification, Groq probe/configuration and recovery documentation.

### Partially completed or operationally limited

- The integrated Windows stack is verified locally, but n8n is installed from the deprecated npm 2.x distribution. n8n reports deprecated internal task-runner and package settings. Use a supported isolated deployment before production.
- The local stack's PostgreSQL path is verified in the isolated acceptance run. Earlier per-feature reports mainly verified SQLite; do not infer production durability from SQLite tests alone.
- Actual supplier contracts and policies are not present. RAG verification used authorized synthetic documents only.
- `OLLAMA_BASE_URL` and `OLLAMA_MODEL` are configured as future options, but Ollama is not required by current workflows.

## 5. Database schema, migrations and API

### Migrations

Current Alembic state is `0009 (head)` in the default SQLite database. Revisions:

1. `0001_initial_database_schema.py` — users, suppliers, products, supplier products, quotations, inventory and legacy purchase orders.
2. `0002_authentication.py` — password credentials, constrained roles and `auth_sessions`.
3. `0003_catalog.py` — synthetic/activity flags, capacity and lead-time fields.
4. `0004_inventory.py` — planning fields, versioned inventory balances and opening snapshots.
5. `0005_orders.py` — workflow status, order status events, receipts and receipt items.
6. `0006_disruptions.py` — disruption reviews, evidence, agent steps/results and decisions.
7. `0007_negotiations.py` — persisted negotiation evidence, proposals and decisions.
8. `0008_documents.py` — scoped source documents, extracted chunks and retrieval index data.
9. `0009_signal_intake.py` — fingerprint deduplication and internal notification delivery state.

### Current tables

`users`, `auth_sessions`, `suppliers`, `products`, `supplier_products`, `supplier_quotations`, `inventory`, `inventory_transactions`, `purchase_orders`, `purchase_order_items`, `order_status_events`, `order_receipts`, `order_receipt_items`, `disruption_reviews`, `signal_intake`, `negotiations`, `source_documents`.

Important constraints include unique supplier codes/SKUs/order numbers, supplier-product and quote uniqueness, positive quantities/capacities, bounded inventory (`0 <= reserved <= on_hand`), Decimal `Numeric(12,4)` prices, single-currency orders, valid workflow transitions, unique receipt references, and version-based atomic updates.

### API endpoint groups

- Public: `GET /`, `GET /api/v1/health`, `/docs`, `/openapi.json`.
- Auth: `POST /api/v1/auth/register`, `POST /login`, `GET /me`, `GET /access/{workspace}`, `POST /logout`.
- Catalog: CRUD under `/api/v1/suppliers`, `/products`, `/supplier-products`, `/quotations`.
- Inventory: `GET/POST /api/v1/inventory`, item `GET/PATCH/DELETE`, transaction collection and `POST /{stock_id}/transactions`.
- Orders: collection CRUD under `/api/v1/orders`, item CRUD under `/{order_id}/items`, `POST /status`, `GET/POST /receipts`, and `POST /review`.
- Disruptions: `GET /api/v1/disruptions`, `GET /activity`, `POST /analyze`, `POST /{review_id}/decision`.
- Procurement: `GET /api/v1/procurement`, `POST /optimize`, `POST /drafts`.
- Negotiations: `GET/POST /api/v1/negotiations`, `GET /{proposal_id}`, `POST /{proposal_id}/decision`.
- Documents/RAG: `GET/POST /api/v1/documents`, `POST /ask`, `DELETE /{document_id}`.
- Analytics/reports: `GET /api/v1/analytics`, `GET /api/v1/reports`.
- Automation: `GET /api/v1/automation`, `POST /sync`, `POST /probe`, authenticated machine-token jobs `POST /jobs/intake` and `POST /jobs/notify`.

Route implementations are in `backend/api/`, auth in `backend/auth/routes.py`, and the application wiring is in `backend/main.py`.

## 6. Genuine dataset, preprocessing and EDA

Dataset: USAID SCMS Delivery History Dataset, acquired from the pinned GitHub mirror commit `137d18708d71e181dcfcd4ef34bc555d42a16314`; catalogue source is AmeriGEOSS/USAID asset `a3rc-nmf6`. The unchanged CSV is `data/raw/SCMS_Delivery_History_Dataset.csv` and is Git-ignored.

- File size: 3,785,904 bytes.
- SHA-256: `918b992dd3e8d4b64d2a727b2c4ea607603d0c58f19484e73f7b78528c6a8673`.
- Rows: 10,324 shipment line items. Columns: 33.
- Blank cells: 287, all in `Line Item Insurance (USD)`.
- Distinct literal vendors: 73. Purchase orders: 6,233. Shipments/order-shipment pairs: 7,030. Countries: 43.
- Parsed delivery dates: scheduled and delivered fields both parse for all 10,324 rows. PO-sent date parses for 4,592 rows and is missing/placeholder for 5,732.
- Delay distribution: 1,186 late (11.49%), 2,814 early, 6,324 same-day. Range −372 to +192 days; median delay is 0 overall and 12 days among late lines.
- Air is the most common recorded mode with 6,113 lines. Unadjusted late shares were 9.6% for air and 17.5% for ocean.
- ARV is 82.8% of line items. South Africa has 1,406 lines. August 2014 is the highest-volume month at 236 lines.
- Nonnumeric values remain missing rather than fabricated: 4,126 freight-cost cells and 3,952 weight cells. Explicit placeholders such as `N/A`, `Date Not Captured` and `Pre-PQ Process` are documented.
- Cleaning retained all 10,324 rows. No exact duplicates, invalid/missing quantities or unusable schedule/actual dates were removed. Legitimate repeated order/shipment lines were retained.
- Scripts: `backend/ml/download_data.py`, `profile_scms.py`, `preprocess_scms.py`, `eda_scms.py`. Notebooks: `notebooks/01_data_cleaning.ipynb`, `notebooks/02_eda.ipynb`. Outputs are under `data/processed/` and `outputs/scms_eda/`.

License/rights remain unresolved: the catalogue exposes conflicting CC BY-ND and CC BY wording, while the mirror repository lists MIT without proving dataset ownership. Do not publish raw or derived SCMS data until rights and attribution are confirmed. SCMS rows are not inserted into operational application tables.

## 7. ML status, features and limitations

The requested classifier-training phase was intentionally removed. There is **no trained ML model, no saved classifier pipeline, no selected ML model, and no model evaluation metric** in this repository. XGBoost, Random Forest, Logistic Regression and other classifier comparisons were not retained as application functionality.

The only retained predictive-analysis preparation is leakage-aware data cleaning and EDA. Potential outcome-only fields include delivered date, delivery recorded date, observed delay and any derivatives. PO release is the proposed prediction timestamp, but the CSV lacks versioned snapshots proving when schedules, modes, costs or other fields were known. Any future model must use chronological order/shipment-grouped splits, fit preprocessing on training data only, and use prior-outcome supplier features only.

Current application risk decisions are deterministic: missing schedules, overdue dates, stock thresholds, coverage and stockout-before-delivery checks. Groq generates optional language guidance from allowlisted facts. It does not provide a validated probability, benchmark or ML forecast.

## 8. Latest verification results

Evidence from `work/pg-tests.log` and `work/stack-test.log`:

- PostgreSQL-backed backend suite: **100 passed in 107.54 seconds**.
- PostgreSQL 17.12 migration path reached Alembic `0009` successfully.
- Live integrated workflow passed: login, catalog, inventory, orders, order review, document upload/retrieval, Groq probe, disruption analysis, procurement optimization, negotiation, analytics, six report sections, mobile checks, CSV export and retry recovery.
- Groq probe and document answer returned HTTP 200 in the isolated run. Both LangGraph advice steps used Groq in the verified scenario.
- n8n intake captured 2 signals on first run and 0 on repeat. Notification delivered 0 before approval, 1 after approval and 0 on replay.
- Frontend lint, TypeScript checks and production build passed in the feature reports and integrated browser verification. Chrome desktop and mobile smoke tests passed.
- SQLite persistence, migrations, relationships, constraints, inventory atomicity and order receipt rollback were also tested in isolated feature suites. PostgreSQL was the final integrated stack test.

Do not treat test fixtures as operational evidence. Browser scenarios use labelled synthetic records. One stack log includes a recoverable PostgreSQL pool timeout during scheduled activity; the run continued and the acceptance workflow passed.

## 9. Environment, dependencies and startup

Actual local checks on 14 December 2026:

```text
System Python: Python 3.12.10
Project venv: Python 3.13.17
venv pip: 26.2.2
Node.js: v26.15.0
npm: 11.21.3
Git: 2.56.1.windows.2
Embedded PostgreSQL: 17.12
n8n: 2.50.9
Alembic current: 0009 (head), SQLite default
```

Install backend requirements only when needed:

```powershell
Set-Location -LiteralPath 'C:\Users\gavva\Documents\Codex\2026-12-13\initialize-supplyguard-ai-a-multi-agent'
if (-not (Test-Path -LiteralPath .venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Recommended integrated Windows demo:

```powershell
.\.venv\Scripts\python.exe -m automation.start
```

Open `http://127.0.0.1:3000/login`, FastAPI at `http://127.0.0.1:8002/docs`, and n8n at `http://127.0.0.1:5678`. The launcher starts the project-local PostgreSQL profile when configured. Standalone SQLite commands are documented in `README.md` and `docs/operations.md`.

Manual split startup:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8002
$env:NEXT_PUBLIC_API_BASE_URL = 'http://127.0.0.1:8002'
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run start -- --hostname 127.0.0.1 --port 3000
```

Required configuration is in `.env.example`: `DATABASE_URL`, `NEXT_PUBLIC_API_BASE_URL`, `SUPPLYGUARD_JWT_SECRET`, `SUPPLYGUARD_CORS_ORIGINS`, `GROQ_API_KEY`, `GROQ_MODEL`, `SUPPLYGUARD_AUTOMATION_TOKEN`, `N8N_BASE_URL` and optional Ollama settings. Never put secrets in frontend variables, workflow exports, screenshots or Git.

## 10. Current phase and unfinished tasks

The project is in **Phase 5 — Release readiness**. Core functionality is implemented and the integrated acceptance flow passes, but release readiness is not complete.

Pending:

- Formalize a repeatable release acceptance report for clean PostgreSQL and n8n environments.
- Exercise backup/restore and recovery procedures against PostgreSQL without using live-data downgrades.
- Replace or isolate the deprecated npm n8n runtime before any hosted deployment. Configure external task runners and explicit deprecation settings.
- Add production-grade secret management, HTTPS, monitoring, rate limits, database backup policy and deployment documentation.
- Obtain authorized real supplier contracts/policies if the RAG library is to move beyond synthetic documents.
- Resolve SCMS dataset licensing and attribution before publishing raw or derived artifacts.
- Scale RAG indexing beyond in-memory BM25 if document volume grows.

## 11. Known errors, blockers and technical decisions

- A stale Uvicorn process can still serve old routes. Restart it after code or migration changes.
- System Python is 3.12.10 while the project venv is 3.13.17. Use `.venv\Scripts\python.exe` for all project commands.
- n8n npm distribution reports deprecated package/internal task-runner settings and no optional Python task runner. Current workflows do not use Python Code nodes.
- PostgreSQL pool exhaustion was observed once in a scheduled run (`No pooled connection available for the ping`); the integrated test continued. Investigate pool sizing/health checks before production.
- Current operational signals are intentionally current-database checks. Historical SCMS records do not feed disruption detection or operational totals.
- Synthetic records, screenshots and test databases are not production evidence.
- No automatic external notification, supplier contact, purchase order approval or stock movement is permitted by the current design.
- SQLite is the local default. Numeric/Decimal correctness and production durability must be rechecked on PostgreSQL for any new schema or financial feature.
- Local default JWT signing keys are process-generated. Configure a shared private key for persistent multi-worker use and production HTTPS cookies.

## 12. Remaining roadmap in implementation order

1. Freeze current behavior with a clean Phase 5 acceptance checklist and a fresh PostgreSQL/n8n run.
2. Add and verify PostgreSQL backup/restore, connection-pool health, migration rollback rehearsal on disposable copies and audit-log recovery checks.
3. Replace the deprecated local n8n packaging with a supported isolated deployment and external task runner, keeping the same approval and replay protections.
4. Harden secrets, HTTPS, CORS, session policy, observability, rate limiting and deployment configuration.
5. Obtain authorized supplier documents and test RAG scoping/citation with non-synthetic content.
6. Add larger-library retrieval and indexing only when document volume requires it.
7. Revisit any ML or forecasting requirement only after a defensible prediction timestamp, versioned features, licensed data and leakage-safe evaluation are available. Do not reintroduce classifier training by assumption.
8. Prepare final academic evidence pack: report, A3 infographic, 9-slide deck, walkthrough and clearly labelled screenshots.

## 13. Permanent development rules

- Read `AGENTS.md` and `DEVELOPMENT_PLAN.md` before every change.
- Implement only the authorized phase. Do not rebuild completed features.
- Preserve `work/`, `outputs/`, existing database records and user changes.
- Keep Windows compatibility. Prefer PowerShell commands and standard path APIs.
- Do not fabricate data, metrics, screenshots, test results, reliability scores or production evidence.
- Keep genuine historical data separate from synthetic operational records.
- Keep credentials, private datasets, local `.env`, generated artifacts and n8n credentials outside Git.
- Never expose API keys or passwords in source, reports, screenshots or chat.
- Use migrations for schema changes and back up databases before upgrades.
- Use Decimal for monetary values and atomic/versioned transactions for inventory and orders.
- Keep human approval before supplier communication or operational action.
- Report commands actually run, results, warnings and blockers.

## 14. Exact next task for the new AI model

**Implement the Phase 5 release-readiness acceptance and recovery package.** Do not add new product features. Create a reproducible Windows acceptance script/report that starts an isolated PostgreSQL database and n8n profile, runs migrations, executes the existing end-to-end workflow (Groq probe, document retrieval, disruption review, sourcing, negotiation, analytics, intake, approval-gated notification and replay), checks PostgreSQL backup/restore and connection-pool recovery on disposable data, and records actual results. At the same time, document the n8n deprecation warnings and the supported replacement path. Preserve the existing SQLite profile, synthetic data boundaries, credentials and all current APIs. Finish by updating `DEVELOPMENT_PLAN.md`, `CHANGELOG.md` and `docs/operations.md` with only observed results.

