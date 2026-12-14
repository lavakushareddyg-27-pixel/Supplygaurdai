# Changelog

## Unreleased

- Added the project-local PostgreSQL 17 and n8n integration profile, a verified one-time SQLite import, scheduler status in Agent Activity, and a Chrome workflow test with live Groq. Fixed negative PostgreSQL intake counts by counting returned fingerprints. The original SQLite profile remains available.

- Added migration 0009 for signal intake and internal notifications, inactive n8n schedules, Groq connection diagnostics, local key rotation and a masked setup command. See the [operations guide](docs/operations.md).

- Added Analytics and Reports with current database counts, open order values by currency, source filters, analyst-safe negotiation summaries and searchable CSV exports.

- Added the Documents workspace, local BM25 retrieval, optional cited Groq answers, scoped agent evidence and archival. Install updated backend requirements and migrate to `0008`.

- Added supplier negotiations from eligible procurement offers, Groq buyer guidance, quote-based draft terms and decision history. Apply Alembic revision `0007`.

- Added Procurement comparisons, alternative sourcing from disruptions, minimum-cost and earliest-delivery allocation, quote exclusions and atomic creation of draft purchase orders.

- Added order and inventory disruption detection, LangGraph orchestration with Groq guidance, review decisions and persistent Agent Activity. Apply Alembic revision `0006`.

- Replaced classifier training with purchase order schedule checks and optional Groq advice. Removed the local training artifacts and retained SCMS cleaning and exploratory analysis.

- Added reproducible SCMS cleaning and EDA, outcome and candidate projections, a row-level exclusion audit, and eight descriptive charts. The raw snapshot stays unchanged. Data files and generated outputs stay local.

- Added a pinned acquisition command, SHA-256 verification, schema checks, and a read-only profile for the SCMS delivery-history dataset. Documented catalogue licensing discrepancies and prediction-time leakage risks.

- Added purchase order and line management, supplier and quotation validation, precise single-currency totals, shipment status, and calendar-based overdue indicators.
- Added migration `0005` for order schedules, status history and deduplicated delivery receipts linked to inventory transactions.
- Connected Orders to FastAPI with search, filters, sorting, pagination, role-based controls and partial delivery.

- Added inventory management, paginated transaction history, stock alerts, and coverage and stockout estimates based on explicitly sourced daily demand.
- Added Alembic revision `0004`. Existing stock gets an opening snapshot. Balances and history now update atomically with version checks. The optional development seed includes three synthetic opening entries.
- Connected the Inventory workspace to FastAPI with role-based actions, searchable stock and history views, movement previews, archive and restore, and desktop and mobile layouts. Product availability excludes archived records.

- Added authenticated supplier, product, supplier-product link, and quotation APIs with search, sorting, filtering, and pagination. Administrators and Procurement Managers can make changes. Analysts have read-only access.
- Added Alembic revision `0003` for soft deactivation, synthetic labels, per-order capacity, and delivery lead times. Existing stock and order records are retained.
- Connected Suppliers and Products to the API with responsive directories, linked detail views, forms, and error recovery. Added tests for persistence, permissions, stock, compatibility, quote validity, and duplicate identifiers.

- Migrated users in place and added revocable sessions, Argon2id passwords, expiring JWT cookies and role checks.
- Added sign-in, registration, protected Next.js workspaces, account sign-out, and local demo credential provisioning.

- Created the Phase 0 module layout and project documentation.
- Added repository contributor instructions, ignore rules, and a local environment template.
- Organized backend modules and separated raw, processed, simulated, and document data directories.
- Added the FastAPI backend foundation with environment settings, local CORS, startup and error logging, and Swagger API documentation.
- Added API information and liveness endpoints, Pytest coverage, and Windows setup instructions.
- Added the responsive Next.js workspace shell, collapsible navigation, and 12 App Router destinations.
- Connected the dashboard and top bar to the FastAPI health endpoint with automatic refresh, loading, failure, and retry states.
- Added eight SQLAlchemy tables, an initial Alembic migration, SQLite and PostgreSQL configuration, and a database connectivity command.
- Added a deterministic synthetic development seed and tests for persistence, relationships, integrity constraints, and migration rollback.
