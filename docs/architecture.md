# Proposed architecture

The Next.js operator interface calls a FastAPI service for disruption cases and review decisions. FastAPI validates requests and stores normalized events, case state, and review history in PostgreSQL. The backend invokes a LangGraph workflow for cases that need assessment.

In the current frontend foundation, the browser calls the FastAPI liveness endpoint through the shared API client in `frontend/src/lib/`. The App Router layout provides the sidebar, top navigation, and connection state across routes. The API base URL comes from `NEXT_PUBLIC_API_BASE_URL`, and FastAPI CORS controls which frontend origins can read the health response.

## Authentication and workspace access

The Next.js sign-in and registration forms call same-origin handlers under `/api/auth/`. The handlers check the origin and a custom request header on POST, forward requests to FastAPI, and return the HttpOnly session cookie. The Next.js server checks `/api/v1/auth/me` before rendering protected pages. The browser rechecks on focus, page restoration, and once per minute. A session deadline triggers a return to sign-in.

FastAPI uses Argon2id for passwords. Each login or registration creates a database session and a signed HS256 JWT containing the subject, session ID, issue time, expiry, issuer, and audience. The API verifies the signature and claims and checks the active session and current database role on each authenticated request. Logout deletes the current session. New sessions clear expired rows. The root, liveness check, API documentation, login, and registration remain public.

Public registrations receive Analyst access. Procurement Manager adds Procurement, Negotiations and Documents. Administrator adds Settings. The policy lives in `backend/auth/security.py` and supplies the workspace list used by the frontend and the API access check.

## Supplier and product management

Both directories share the components in `frontend/src/components/catalog/`. The browser sends requests to the same-origin Next.js handler under `/api/catalog/`. It accepts only the four catalog collections and optional numeric record IDs, checks the origin and workspace header on writes, and forwards the session to FastAPI. Private responses bypass caches. FastAPI checks the authenticated role on every request, including direct calls. Only Administrators and Procurement Managers can write.

The [catalog endpoints](../README.md#catalog-api) live in `backend/api/catalog.py`. Pydantic input and response contracts live in `backend/schemas/catalog.py`. The SQLAlchemy service in `backend/services/catalog.py` applies search, filters, stable sorting, and pagination in the database. It aggregates available inventory across warehouses, counts active links, and resolves the applicable per-order capacity. A missing stock row produces a null availability. Delivery lead times come from individual supplier-product links.

Revision `0003` adds activity and synthetic flags to the four catalog tables. It tags known seed identifiers and dependent records. The service inherits synthetic labels on new links and quotations. An active link fixes the supplier and product for a quotation. Product units are locked once stock, orders, or links reference them. The service checks current quotation minimums before lowering capacity and derives expiry from the UTC date. Deactivation updates affected links and quotations in one transaction, preserving foreign keys and historical records.

## Inventory control

The Inventory page uses the authenticated Next.js proxy under `/api/catalog/inventory` and the [FastAPI inventory routes](../README.md#inventory-api). The shared proxy allows inventory collection, numeric record and transaction paths. FastAPI verifies the current database role on every request. Analysts can read stock levels and history. Administrators and Procurement Managers can change stock and planning settings.

Each product and warehouse has a stable row in `inventory`. Revision `0004` initializes version 1 and records the balance at migration time. The opening entry has no user and makes no claim about earlier movements. Synthetic stock inherits the product flag. Rates have a separate demand source. Planning inputs are nullable so a missing rate remains distinct from zero.

The service reads the balance, checks the submitted version, computes the proposed quantities, and rejects any result outside `0 <= reserved <= on_hand`. A conditional SQL update requires the same version and increments it. The service inserts the corresponding transaction snapshot before committing. A failed insert rolls back the update. Concurrent changes, including SQLite write contention, return a conflict so the operator can review fresh stock. A unique inventory and version pair prevents duplicate history at a given revision. Empty balances can be archived and restored without losing history.

The ledger stores signed on-hand and reserved changes, resulting balances, planning inputs, event type, actor reference, optional note and timestamp. History has no API for rewriting entries. Display names and product labels come from the referenced records. The service calculates [risk and coverage](../README.md#stock-and-risk-calculations) on read. These estimates require no external data or trained model.

## Purchase orders and delivery

Orders use `backend/api/orders.py`, `backend/schemas/orders.py` and `backend/services/orders.py`. The workspace calls the authenticated Next.js proxy, which allows order, line, status and receipt paths. Administrators and Procurement Managers can write. Analysts can read. Authoritative validation happens in FastAPI.

The order version is incremented by a conditional update before any existing order changes. Receipt posting validates all remaining quantities, writes the receipt, posts stock using the inventory service within the same transaction, and updates received quantities and lifecycle state. The database reserves each normalized receipt reference per order and links every receipt line to its inventory transaction. A stock or order conflict rolls back the entire delivery.

Revision `0005` adds workflow status while retaining the original status column and previous order and item values. Status events capture the transition or migration snapshot. Actual dates come from receipt records, with the final order date based on the latest delivery. Calendar-based overdue flags depend on the open status and the expected date.

## Database foundation

SQLAlchemy defines the current procurement schema and Alembic manages changes. The default development database is SQLite with foreign keys enabled on every connection. A PostgreSQL `DATABASE_URL` selects psycopg. The API liveness check runs independently of the database connectivity command.

| Table | Data and relationships |
| --- | --- |
| `users` | Unique email, display name, constrained role, and optional Argon2id hash. Legacy users retain order attribution and require credentials to sign in |
| `auth_sessions` | Random session identifier, user reference, creation timestamp and indexed expiry. Deleting the user removes their sessions |
| `suppliers` | Unique supplier code, name, optional contact email and per-order capacity |
| `products` | Unique SKU, name, and unit of measure |
| `supplier_products` | Supplier-to-product link with optional capacity and delivery lead time in days, unique by supplier and product and by supplier and supplier SKU |
| `supplier_quotations` | Quoted price, currency, quantity minimum, and validity dates for a supplier product |
| `inventory` | Unique product and warehouse, bounded balances, version, planning inputs, provenance and activity flags |
| `inventory_transactions` | One entry per inventory version with a creation timestamp, user reference, deltas and resulting balance |
| `purchase_orders` | Unique order number, supplier, creator, currency, lifecycle, destination, schedule and version |
| `purchase_order_items` | Product, ordered and received quantities, unit price and optional quotation per line |
| `order_status_events` | Lifecycle events, timestamps, actor and migration or archive notes |
| `order_receipts` and `order_receipt_items` | Unique receipt reference per order, actual delivery date, destination, received quantities and linked stock transactions |

Operational tables use integer primary keys. Mutable records have creation and update timestamps. SQLAlchemy updates the latter on updates it issues. Purchase order lines cascade on order deletion. Remaining operational foreign keys prevent deletion of referenced records. Indexes support foreign-key lookups, warehouse lookup, transaction type, and order and quotation filtering by date.

Unit prices use SQLAlchemy `Numeric(12, 4)` and Python `Decimal`. PostgreSQL enforces the numeric precision and scale. SQLite uses numeric affinity, which makes it suitable for local workflow tests and gives PostgreSQL the role of validating exact storage and financial calculations.

```mermaid
flowchart LR
    UI[Next.js operator interface] --> API[FastAPI service]
    N8N[n8n intake workflows] --> API
    API --> DB[(PostgreSQL)]
    API --> G[LangGraph case workflow]
    G -->|Impact and recommendation| GROQ
    G --> RAG[RAG evidence retrieval]
    API --> CHECKS[Order schedule checks]
    CHECKS -->|Optional summary| GROQ[Groq API]
    G --> OPT[Mitigation scenario comparison]
    G --> O[Ollama]
    G --> REVIEW[Operator review]
    REVIEW --> API
    API -->|Approved notifications| N8N
```

## Case workflow

The implemented [disruption review](../README.md#disruptions-and-agent-activity) uses the inventory and order services, LangGraph and Groq. Revision `0006` stores evidence, agent outputs and buyer decisions. The broader workflow below describes planned integrations.

1. Intake validates and deduplicates incoming disruption reports using a source and event identifier. Manual case creation uses the same API contracts.
2. The triage agent identifies the affected suppliers, shipments, or inventory and records missing inputs.
3. Retrieval attaches source passages to the case. Groq receives approved excerpts for buyer guidance. Matching local-only text stays available to buyers for inspection.
4. The impact agent can use deterministic schedule flags and inventory coverage as evidence. The buyer reviews any generated advice.
5. The recommendation agent compares mitigation scenarios against known constraints and presents feasible options and trade-offs for operator review.
6. The system records the operator decision and any approved follow-up. n8n handles external intake and approved notifications.

## Data boundaries

Revision `0008` stores document metadata, SHA-256 digests, extracted passages and term frequencies in the application database. Ingestion normalizes whitespace and uses overlapping passages of up to 900 characters within each PDF page or document body. Local BM25 ranking considers matching synthetic status, supplier scope and optional category. It returns up to five passages, with at most two per source. Ranking scans the active library in memory and suits small collections. Exact term matching can miss paraphrases.

Case and negotiation fingerprints include the matched evidence. Changes can invalidate a pending decision. Archived records remain available for audit. Agent prompts include only excerpts flagged for Groq. The interactive question route also requires per-query opt-in. Invalid citation IDs, unsupported numeric tokens, missing keys or provider failures lead to local results. See [document retrieval](../README.md#document-retrieval).

## Backend layout

| Directory | Planned responsibility |
| --- | --- |
| `backend/api/` | FastAPI routes and request handling |
| `backend/models/` | PostgreSQL persistence models |
| `backend/schemas/` | Request, response, and domain validation schemas |
| `backend/services/` | Case management, business rules, and orchestration entry points |
| `backend/auth/` | Authentication and authorization |
| `backend/agents/` | LangGraph workflows and agent logic |
| `backend/ml/` | Local SCMS acquisition, cleaning and exploratory analysis |
| `backend/rag/` | Document ingestion, indexing, retrieval, and source attribution |
| `backend/llm/` | Groq order review client and future local inference integrations |
| `backend/optimization/` | Constraint models and mitigation scenario comparison |
| `backend/tests/` | Backend unit and integration tests |

The workspace-level `tests/` directory is for cross-component and end-to-end tests.

## Local data layout

| Directory | Planned contents |
| --- | --- |
| `data/raw/` | Approved source data as received |
| `data/processed/` | Validated or transformed data derived from recorded inputs |
| `data/simulated/` | Explicitly labeled simulated inputs with documented assumptions |
| `data/documents/` | Approved source documents for retrieval |

Git tracks the directory markers. Dataset and document contents stay local. Record the source, permitted use, and derivation of data when adding it in a later phase.
