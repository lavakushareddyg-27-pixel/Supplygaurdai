# Development plan

## Phase 0 · Workspace initialization

Inspect the workspace and check local tool versions. Establish the module layout, initialize Git if needed, and document the architecture, environment settings, and development sequence. Validate the scaffold and report any unavailable tools.

Keep backend modules under `backend/` and local data under `data/` as described in the [architecture](docs/architecture.md). Ollama setup belongs to the retrieval and agents phase.

## Phase 1 · Application foundation

Set supported runtime versions. Create the Next.js, TypeScript, and Tailwind CSS frontend shell, the FastAPI service, and PostgreSQL migrations. Establish local setup and validation commands for Windows. Exit when the frontend and API start locally and a database connectivity check and initial migration succeed.

- Backend foundation implemented with environment configuration, logging, local frontend CORS, API information and liveness endpoints, Swagger UI, and Pytest coverage. See the [Windows setup and test commands](README.md).
- Frontend foundation implemented with a responsive workspace shell, 12 navigable pages, a shared API client, and live backend status. Suppliers, Products, Inventory, and Orders are connected to FastAPI. Planned workspaces retain integration notes.
- Database foundation implemented with SQLAlchemy models, an Alembic revision, SQLite development storage, PostgreSQL URL support, and a repeatable synthetic seed. The [database instructions](README.md) cover setup and verification. Live PostgreSQL verification requires a reachable PostgreSQL instance.
- Authentication and workspace authorization implemented in revision `0002`. Verify public Analyst registration, login, session expiry and revocation, and role-specific navigation with [local demo accounts](README.md#sign-in-and-local-demo-users).
- Supplier and product management implemented in revision `0003`. [Catalog setup and verification](README.md#manage-suppliers-and-products) cover role permissions, mapping compatibility, price and capacity checks, quotation expiry, stock availability, and retained history. The seed remains synthetic.
- Inventory management implemented in revision `0004`. [Inventory setup and verification](README.md#manage-inventory) cover opening balances, stock movements, reservations and releases, per-warehouse thresholds, deterministic coverage and stockout estimates, atomic writes, read-only Analyst access and transaction history. Live PostgreSQL verification remains outstanding.
- Purchase order management implemented in revision `0005`. [Order setup and workflow](README.md#manage-purchase-orders) cover multi-line orders, Decimal totals, deterministic overdue indicators, lifecycle history, partial delivery, and atomic inventory receipts.

## Phase 2 · Data intake and risk baselines

Maintain provenance and quality checks for historical analysis. Use operational purchase orders for reviewable schedule checks and optional Groq explanations.

- Acquisition and profiling completed for the pinned SCMS delivery-history mirror. The unchanged, Git-ignored CSV is under `data/raw/`. The [dataset notes](docs/dataset_details.md) record provenance, integrity, timing risks and unresolved license metadata.
- Deterministic cleaning and descriptive EDA completed with separate candidate and outcome files, local audit and statistics, and reproducible notebooks. [SCMS analysis guide](docs/scms_analysis.md)

- Added [order review](README.md#review-delivery-schedules) with supplier history, date checks and optional Groq advice. Verify the live provider with a configured backend key.

## Phase 3 · Retrieval and agents

- Implemented operational detection, LangGraph triage, Groq impact and recommendation stages, local fallback and human review in revision `0006`. The [workflow guide](README.md#disruptions-and-agent-activity) covers the APIs and controls. Verified the decision history with a synthetic order and live Groq in Chrome.

- Implemented [document retrieval](README.md#document-retrieval) in revision `0008`. Verified supplier scoping, cited Groq answers, order review, disruption and negotiation evidence, local fallback and archival with isolated synthetic documents. Actual supplier documents must be supplied by an authorized buyer.

## Phase 4 · Mitigation and automation

- Implemented [analytics and reports](README.md#analytics-and-reports) for six workspaces with authenticated snapshots, source filters, detail tables and CSV export. Verified Chrome navigation, filtering, export, mobile layout and recovery after a simulated request failure on an isolated database. No schema changes.

- Implemented [supplier negotiations](README.md#supplier-negotiations) with LangGraph, Groq buyer guidance, deterministic supplier drafts and persisted internal decisions in revision `0007`. Chrome verification used isolated synthetic records for price matching, expedited delivery, approval, copying and rejection.

- Implemented [alternative supplier comparison and procurement optimization](README.md#procurement-and-alternative-suppliers) for individual products with split allocations and buyer-initiated draft creation. Chrome verification covered disruption handoff, eligibility, both objectives and persistent drafts on an isolated synthetic catalog.

Compare mitigation scenarios against explicit capacity, cost, and lead-time constraints. Add n8n intake and notification workflows with retry handling. Exit when an integration test verifies repeatable intake, feasible options, and approval before external notifications or operational actions.

## Phase 5 · Release readiness (current)

Revision 0009 adds deduplicated intake and approval-gated internal notifications. The [Windows integration profile](docs/windows-stack.md) uses PostgreSQL and a private n8n instance. The live Chrome test exercised Groq retrieval, order review, disruption analysis, sourcing, negotiation, notifications and reports with isolated synthetic records. n8n CLI execution verified repeat intake, pending review suppression, delivery after approval and replay protection. Both five-minute schedules also completed successfully after the machine resumed. The [operations guide](docs/operations.md) covers local configuration and recovery.

Run end-to-end scenarios, exercise recovery and audit paths, and document operating procedures. Exit when the agreed acceptance checks pass and remaining limitations are recorded.
