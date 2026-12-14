# SupplyGuard AI

SupplyGuard AI identifies supply chain disruptions, gathers supporting evidence and helps buyers compare mitigation options.

For the [Windows integration profile](docs/windows-stack.md), run `.\.venv\Scripts\python.exe -m automation.start` from the project root. Open [SupplyGuard](http://127.0.0.1:3000/login) and [n8n](http://127.0.0.1:5678). This profile starts the PostgreSQL-backed API, production frontend and internal notification workflows. The standalone setup below defaults to SQLite.

The workspace includes role-based access, supplier and product management, inventory, purchasing, LangGraph reviews, Groq advice, document retrieval, negotiations and reporting.

## Repository layout

| Directory | Planned responsibility |
| --- | --- |
| `frontend/` | Operator interface with Next.js, TypeScript, and Tailwind CSS |
| `backend/` | FastAPI, PostgreSQL persistence, LangGraph agents, ML, RAG, and optimization |
| `data/` | Local storage for raw, processed, and simulated data and source documents |
| `notebooks/` | Exploratory analysis and reproducible experiments |
| `automation/` | n8n workflows and integration documentation |
| `tests/` | Cross-component integration and end-to-end tests |
| `docs/` | Architecture and project documentation |

## Windows workspace checks

Run these commands from PowerShell to check tool availability.

```powershell
python --version
python -m pip --version
node --version
npm.cmd --version
git --version
```

## Run the backend on Windows

From the repository root in PowerShell, use Python 3.12 or newer. The commands reuse an existing virtual environment and apply pending migrations before starting FastAPI. Restart an older Uvicorn process to load new routes.

```powershell
if (-not (Test-Path -LiteralPath .venv\Scripts\python.exe)) {
    python -m venv .venv
}
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest -q backend\tests
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

| URL path | Purpose |
| --- | --- |
| `GET /` | API name and link to Swagger UI |
| `GET /api/v1/health` | API process liveness, returning `{"status":"ok"}` |
| `POST /api/v1/auth/register` | Accept `display_name`, `email` and `password` as JSON and sign in a new Analyst |
| `POST /api/v1/auth/login` | Accept `email` and `password` as JSON and set the session cookie |
| `POST /api/v1/auth/logout` | Revoke the current session and clear the cookie |
| `GET /api/v1/auth/me` | Return the authenticated profile, role, allowed workspaces, and expiration time |
| `GET /api/v1/auth/access/{workspace}` | Check access by workspace slug. Missing sessions return 401 and disallowed roles return 403 |
| `/docs` | Interactive Swagger API documentation |
| `/openapi.json` | OpenAPI schema |

Open [Swagger UI](http://127.0.0.1:8000/docs) after starting the server.

### Backend environment variables

Set overrides in the PowerShell session before starting Uvicorn. For example, `$env:SUPPLYGUARD_LOG_LEVEL = 'DEBUG'`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SUPPLYGUARD_APP_NAME` | `SupplyGuard AI` | API name and documentation title |
| `SUPPLYGUARD_LOG_LEVEL` | `INFO` | Application log level |
| `SUPPLYGUARD_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Explicit browser origins for credentialed GET, POST, PATCH, and DELETE |
| `SUPPLYGUARD_ENV` | `local` | Set `production` to require a configured signing key, HTTPS cookies, and disable demo provisioning |
| `SUPPLYGUARD_SESSION_MINUTES` | `30` | Absolute JWT and session lifetime in minutes, from 1 to 1440 |
| `SUPPLYGUARD_JWT_SECRET` | Random per local process | Set a private random value of at least 32 bytes through server-side secret management. All workers serving a deployment need the same key. Changing it invalidates existing sessions. |

See the [local operations guide](docs/operations.md) for the launcher on port 8002, masked Groq setup, internal notifications, n8n and recovery. Manual examples using port 8000 require matching frontend configuration. The local backend accepts Groq and automation settings in the root .env file. Other settings use process environment variables. [.env.example](.env.example) lists the options.

## Sign-in and local demo users

Open [Sign in](http://127.0.0.1:3000/login) or [Create an account](http://127.0.0.1:3000/register) after starting both servers. Registration accepts passwords of 15 to 128 characters. The API assigns Analyst and rejects unexpected fields, including role. Open the account menu at the upper right to sign out.

| Role | Allowed workspaces | Default local demo email |
| --- | --- | --- |
| Analyst | Dashboard, Suppliers, Products, Inventory, Orders, Disruptions, Agent Activity, Analytics, Reports | `demo.analyst@example.com` |
| Procurement Manager | All Analyst workspaces plus Procurement, Negotiations and Documents | `demo.procurement_manager@example.com` |
| Administrator | All workspaces including Settings | `demo.administrator@example.com` |

For Windows local SQLite development, run these commands from the repository root after migration. The first command generates independent random passwords and saves encrypted credentials under the ignored `data/.demo/` directory using the current Windows account. Rerunning setup verifies existing credentials and preserves account roles. The second command copies a password to the clipboard and prints the associated email.

```powershell
.\backend\auth\demo.ps1
.\backend\auth\demo.ps1 -CopyPassword analyst
```

Choose `analyst`, `procurement_manager`, or `administrator`. Clear the clipboard after pasting. To customize the initial credentials, supply the corresponding `SUPPLYGUARD_DEMO_<ROLE>_EMAIL` and `SUPPLYGUARD_DEMO_<ROLE>_PASSWORD` in the private process environment before first setup. The Python entry point `python -m backend.auth.demo` accepts all six variables directly.

Keep the signing key and passwords in the backend environment. The Next.js server forwards authentication requests to the configured FastAPI URL and passes back an HttpOnly cookie. Local sessions expire on backend restart when the signing key is generated automatically. For production use HTTPS, configure a shared server-side key and set explicit trusted origins. Each worker limits consecutive sign-in attempts per email to eight within five minutes.

## Manage suppliers and products

For an existing checkout, follow [Run the backend on Windows](#run-the-backend-on-windows) to install the currency validator and apply all pending Alembic revisions. Restart FastAPI and the frontend, then sign in again. Existing rows are retained. Seeding is optional.

Open [Suppliers](http://127.0.0.1:3000/suppliers) or [Products](http://127.0.0.1:3000/products). Administrators and Procurement Managers can add, view, edit, and deactivate records. Analysts can search and view records, including their linked products, suppliers, and quotations. To enter a quotation, create an active supplier and product, link them with a supplier SKU, then select that link in the quotation form.

### Catalog API

Each FastAPI collection supports `GET` for a page and `POST` to create a record (201). Append `/{id}` for `GET`, partial `PATCH`, or soft `DELETE` (204). Sign in first. An absent or expired session returns 401, a prohibited write returns 403, missing records return 404, conflicting changes return 409, and invalid input returns 422.

| Collection | Fields used when creating a record |
| --- | --- |
| `/api/v1/suppliers` | `code`, `name`, optional `contact_email` and `capacity` |
| `/api/v1/products` | `sku`, `name`, optional `unit_of_measure` (defaults to `each`) |
| `/api/v1/supplier-products` | `supplier_id`, `product_id`, `supplier_sku`, optional `capacity` and `lead_time_days` |
| `/api/v1/quotations` | `supplier_product_id`, `quote_number`, `quoted_on`, `currency`, `unit_price`, optional `minimum_quantity` (defaults to 1) and `valid_until` |

Lists return `items`, `total`, `page`, and `page_size`. Use `q` for text search, `status` for `all` (default), `active`, `inactive`, or `expired` (quotations), `sort` for a returned column, and `direction` for `asc` or `desc`. Pages start at 1 and contain 10 rows by default (1–100 allowed). Links and quotations accept `supplier_id` and `product_id`. Quotations also accept `supplier_product_id` and `currency`.

After signing in on the same host, try this query in [Swagger UI](http://127.0.0.1:8000/docs).

```http
GET /api/v1/quotations?status=active&currency=USD&sort=unit_price&direction=asc&page=1&page_size=10
```

### Catalog rules

- Supplier codes and product SKUs are trimmed and uppercased. Deactivation retains identifiers, closes dependent links and quotations, and preserves inventory and order history. Use the inactive filter to review those records.
- Capacity is an optional positive whole number of units **per order**. A product link inherits supplier capacity unless a smaller or equal limit is entered. A current quotation's minimum quantity must fit that limit. Lead time is recorded on the link in nonnegative whole days.
- Prices must be positive decimals with up to eight whole digits and four fractional digits. Enter a recognized ISO 4217 currency. Quote dates cannot be in the future. An optional expiry is inclusive through that UTC date and cannot be in the past when saved.
- Availability sums on-hand stock minus reservations across warehouses. Missing stock, capacity, or lead time remains unknown. The UI labels synthetic seed records and their linked offers. No reliability score is calculated.

To verify manually, add and edit a supplier and product in a test database, link them, and save a quotation. Refresh the page, check search and filters, then deactivate the supplier. Confirm the link and quotation appear as inactive, and check that an Analyst can view records without write controls. The backend commands above run the automated catalog tests with the rest of the suite.

## Manage inventory

From the project root in PowerShell, back up the development database before upgrading. Run the following with the same database configuration used by FastAPI.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m pytest -q backend\tests\test_inventory.py
```

Revision `0004` keeps existing balances and records one opening snapshot for each product and warehouse. It leaves daily demand, safety stock, and reorder levels unset. New installations use the same schema and optional synthetic seed. Start both services using the Windows instructions and open [Inventory](http://127.0.0.1:3000/inventory).

Administrators and Procurement Managers can create stock records, enter movements, edit planning settings, archive empty records and restore them. Analysts can view all balances and transaction history. Click a product name for details, planning settings and recent transactions. Use **Transaction history** for the full searchable ledger.

### Stock and risk calculations

- Available stock equals stock on hand minus reserved units at the warehouse. Reservations and releases change only the reserved balance. Receipts and withdrawals change on-hand stock. Adjustments use a signed change and require a reason.
- Enter a nonnegative daily rate and label its source `observed` or `simulated`. Only simulated rates are accepted for synthetic products. Leave both fields blank for unknown demand. The labels reflect user input and product provenance. Use a test database for simulated operational movements.
- Coverage in days equals available units divided by positive daily demand, displayed to two decimal places. The estimated stockout date is the current UTC date plus the unrounded coverage rounded up to whole days. This assumes constant demand and no replenishment. Zero and missing demand have distinct labels and no coverage or stockout estimate. Dates outside the supported calendar are omitted.
- Zero available units means **Out of stock**. Otherwise, available units at or below safety stock mean **Critical**, followed by **Reorder due** at or below the reorder level. If both thresholds are provided, the reorder level must be at least safety stock. Positive balances without either threshold are unassessed.
- KPI cards cover all active product and warehouse records, independent of the current page or filter. **Low stock** counts all three alert categories. The **All low stock** filter shows those records. The Products page sums available quantities across active warehouses for each product.

### Inventory API

Use a signed-in session in [Swagger UI](http://127.0.0.1:8000/docs). Paths below are relative to `/api/v1/inventory`.

| Method and path | Behavior |
| --- | --- |
| `GET` collection | Paginated balances, risk, coverage, estimated dates and active summary |
| `POST` collection | Create using `product_id`, `warehouse_code`, optional `on_hand`, `reserved` and planning fields |
| `GET /{id}` | Current balance and version |
| `PATCH /{id}` | Update `daily_demand`, `demand_source`, `safety_stock`, or `reorder_level`. Send `is_active: true` to restore an archived record for an active product |
| `DELETE /{id}?expected_version=N` | Archive an empty record and retain its history |
| `GET /transactions` or `GET /{id}/transactions` | Paginated history across the workspace or for one record, newest first |
| `POST /{id}/transactions` | Record `kind`, `quantity`, `expected_version` and optional `note`. Returns the updated balance |

Movement kinds are `receipt`, `withdrawal`, `reservation`, `release` and `adjustment`. Use positive whole units except for adjustments, which can also be negative and require a nonblank `note`. Direct balance edits are rejected. PATCH and movement requests must include the last read `version` as `expected_version` in the JSON body. A stale version returns 409. Refresh and review the balance before resubmitting. Impossible balances and invalid fields return 422. Each accepted change and its history entry commit together.

Both list APIs accept `q` (name, SKU or warehouse), `warehouse_code`, `product_id`, `page` and `page_size` (1–100). Stock accepts `status` (active, archived or all) and `risk` (alert, low, critical, out, healthy or unassessed). History accepts `kind`. The history also includes opening, planning, archive and restore events.

To verify in an isolated database, create a warehouse balance, post a receipt and a reservation, then compare the available quantity with the Products page. Try reserving more than is available and confirm neither the balance nor history changes. Use a second signed-in window to check stale edits, and an Analyst account to check read-only access.

## Manage purchase orders

Back up the database and run `alembic upgrade head` from the repository root using the existing virtual environment. Revision `0005` retains original order and item values. It maps historical submitted orders to Confirmed and historical received orders to Delivered, with a migration status snapshot. Unknown dates stay unset and the migration posts no stock receipts.

Open [Orders](http://127.0.0.1:3000/orders). Administrators and Procurement Managers can create and manage orders. Analysts can read orders, lines, receipts and history. Create a draft with one supplier, currency, warehouse and expected delivery date. Add distinct products, then confirm and ship. For a migrated Confirmed or Shipped order without a warehouse, use **Set receiving schedule** to enter the destination and expected date.

- Drafts can be edited, confirmed, cancelled or archived. Confirmed orders can be shipped or cancelled. A shipped order becomes Partially Delivered or Delivered through receipts. Additional receipts can complete a partially delivered order. Cancelled orders can be archived.
- The supplier and each product need an active catalog link. Each line respects its link quantity limit and lead time, and the sum of line quantities counts toward any supplier per-order limit. Unit prices use four decimal places. All lines share the order currency. Optional quotations must match the link, price, currency and minimum quantity. They must have been published by the order date and still be active and unexpired at confirmation.
- Enter a receipt reference, actual date and quantities received. The reference is unique per order, and the actual date must be between the order date and the current UTC date. Receipt quantities may not exceed outstanding amounts. The final delivery date is the latest date among posted receipts. Receipts open missing active warehouse balances when the product is active. Existing archived stock balances must be restored before receipt.
- **Overdue** means an outstanding Confirmed, Shipped or Partially Delivered order has an expected date before today in UTC. It reports a missed schedule. It gives no forecast of future delays. Synthetic orders are labelled and their receipts can update only synthetic stock.

### Purchase order API

Paths are relative to `/api/v1/orders`. All reads require a session. Writes require Administrator or Procurement Manager access.

| Method and path | Behavior |
| --- | --- |
| `GET` / `POST` collection | List orders or create a draft with optional `items` |
| `GET` / `PATCH` / `DELETE /{id}` | Read details, update a draft or add a missing receiving schedule, or archive a draft or cancelled order |
| `GET` / `POST /{id}/items` | List order items or add a draft line |
| `GET` / `PATCH` / `DELETE /{id}/items/{item_id}` | Read, edit, or remove a draft line |
| `POST /{id}/status` | Confirm, ship or cancel when allowed |
| `GET` / `POST /{id}/receipts` | Read or post actual deliveries. A receipt links each item to its inventory movement |

List filters include `q` (order, supplier, product, SKU or warehouse), `status`, `supplier_id`, `overdue` and `archived`, with `sort`, `direction`, `page` and `page_size`. Existing order writes take `expected_version` in the JSON body, except DELETE, which takes it in the query string. Refresh after a 409 and review the latest state before retrying. Stock updates, receipt lines and status changes commit in one database transaction.

## Acquire the public SCMS dataset

From the repository root in PowerShell, use the acquisition command to download the pinned mirror into `data/raw/` and verify SHA-256. Run the offline profile to reproduce the documented statistics.

```powershell
.\.venv\Scripts\python.exe -m backend.ml.download_data
.\.venv\Scripts\python.exe -m backend.ml.download_data --verify-only
.\.venv\Scripts\python.exe -m backend.ml.profile_scms
```

The CSV stays outside Git and the application database. See the [dataset documentation](docs/dataset_details.md) for source licensing, known gaps, and the data dictionary.

For the next local analysis step, install the analytics requirements, run cleaning and generate the eight charts. The [SCMS analysis guide](docs/scms_analysis.md) includes PowerShell commands, notebook links, output locations and observed results.

## Document retrieval

Install the backend requirements and apply revision `0008` from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest -q backend\tests\test_documents.py
```

1. Sign in as an administrator or procurement manager. Open **Documents → Add document**. Select the supplier for a contract or delivery agreement. A policy can apply to one supplier or the organization. Synthetic and operational libraries are separate.
2. Choose an approved text PDF, DOCX, Markdown or UTF-8 text file. The limits are 3 MiB per upload, 400,000 normalized characters and 200 PDF pages. Scan images require OCR before upload. DOCX extraction covers body paragraphs and tables. Keep your originals for layout and signature checks.
3. Choose **Index document**. Local retrieval is the default. Enabling Groq allows the full text of matching passages, including any sensitive content in them, to be sent to Groq on agent reviews or opted-in questions. Choose this only for authorized material.
4. Select a supplier to search its documents and applicable organization policies. Ask a question using terms from the documents and expand the source passages. Select the Groq option to send your question and eligible excerpts for a cited answer. The [order setup](#review-delivery-schedules) describes server-side Groq configuration. Search works without a key.
5. Archive obsolete sources and index revised versions. Archiving excludes material from future searches. The database retains archived text and prior decision evidence. Review pending decisions again when their sources change.

| Endpoint | Purpose |
| --- | --- |
| GET `/api/v1/documents` | Active source metadata and supplier scopes |
| POST `/api/v1/documents` | Index a file with title, kind, scope, extension, sharing choice and Base64 content |
| POST `/api/v1/documents/ask` | Search and optionally generate an answer |
| DELETE `/api/v1/documents/{id}` | Archive an active source |

Order reviews, disruption analysis and negotiations display matching passages with source IDs. Inventory exceptions use organization policies. Supplier drafts and procurement calculations continue to use validated commercial fields. Analysts receive operational case information with restricted source passages and associated generated advice withheld. Check the excerpts before acting on AI guidance. Citation checks verify source identifiers and numeric overlap, and human review determines whether a passage supports the interpretation.

## Supplier negotiations

Apply Alembic revision `0007` with `.\.venv\Scripts\python.exe -m alembic upgrade head`. Use the backend Groq settings under [delivery schedules](#review-delivery-schedules). Administrators and procurement managers can use these steps.

1. Open **Procurement** directly or from a disruption. Compare suppliers, then choose a negotiation quantity beside an eligible quote. A split allocation defaults to that supplier's share. Other offers default to the smaller of capacity and requested quantity.
2. Select **Negotiate**. Review the quote, competing offers, proposed terms, buyer guidance and supplier draft. The **Negotiations** workspace lists the most recent 100 proposals.
3. Approve the draft to enable copying or reject it to close the review. Approval is internal. Supplier contact, quote updates and order creation are separate buyer actions.

LangGraph checks commercial benchmarks, obtains Groq guidance and composes the draft from validated fields. Competitors must be different suppliers eligible for the same product, currency, deadline and proposed quantity. Each comparison uses standalone capacity per order. It does not reserve units or promise that an alternative supplier can absorb an existing split in addition to its own allocation.

For earliest delivery, a faster competitor supports asking for an earlier date while retaining the current price. Otherwise a lower eligible price supports a price-match request. If neither applies, the draft asks for best terms. Potential reductions use Decimal arithmetic and depend on supplier agreement. Groq receives the request type, quantity, lead days, deadline indicator, number of comparable suppliers and synthetic marker. Guidance stays internal. Missing or invalid Groq responses produce labeled local guidance. The supplier message omits competing suppliers and their quote references.

| Route | Purpose |
| --- | --- |
| GET `/api/v1/negotiations` | Recent proposals and decisions |
| POST `/api/v1/negotiations` | Generate from the procurement request, offer signature, quotation ID and units |
| GET `/api/v1/negotiations/{id}` | Retrieve a proposal and check whether the evidence is current |
| POST `/api/v1/negotiations/{id}/decision` | Record an approval or rejection once |

Identical evidence reopens the saved proposal. Changes to the eligible offer set, planning date (UTC), product or source case can make it historical. Recompare before reviewing changed terms. The default seed has expired quotes. For a working comparison use current quotes with known capacity and lead times. Run `.\.venv\Scripts\python.exe -m pytest -q backend/tests/test_negotiations.py` to exercise isolated cases.

## Procurement and alternative suppliers

Administrators and procurement managers can open **Procurement** directly or choose **Find alternative suppliers** on a current disruption. An order case excludes the original supplier and limits the request to the selected line's unreceived units. Inventory cases select the affected product and warehouse. The buyer specifies replenishment quantity.

1. Choose one product, an exact quantity and an ISO currency. Set an optional delivery deadline and supplier exclusion.
2. Choose **Lowest total cost** or **Earliest complete delivery** and click **Compare suppliers**. The comparison shows the proposed quantities, quote references, per-unit amounts, expected dates and exclusion reasons.
3. Enter a unique order reference and warehouse, then click **Create draft orders**. Each selected supplier gets one numbered draft. Verify the drafts in **Orders** before confirming. The original order stays open, so review existing commitments before confirming a replacement.

The backend checks active compatible mappings and quotations, matching synthetic status, validity on the current UTC date, positive prices, minimum quantities and known lead times. Capacity is per order. The smaller available supplier or mapping limit applies, and missing both excludes the offer. A zero-day lead time is valid. Prices use four decimal places within one currency. Totals exclude freight, taxes and currency conversion. Delivery estimates count calendar days from today.

The optimizer searches exact whole-unit splits using one quotation per supplier. It relaxes minimums to bound cost, then branches on violated minimums. Earliest delivery searches feasible lead-time cutoffs and minimizes cost at the earliest feasible cutoff. The search stops with an explicit error after 20,000 search nodes. Each comparison is independent and reserves no capacity.

| API | Purpose |
| --- | --- |
| GET `/api/v1/procurement` | Active products and suppliers, with optional disruption fingerprint in `case` |
| POST `/api/v1/procurement/optimize` | Compare quotes and return the allocation and its signature |
| POST `/api/v1/procurement/drafts` | Recompute the submitted request, verify its signature and create every draft in one transaction |

The default seed has one mapping per product, missing capacity and lead times, and quotes expiring on February 5, 2026. To exercise a successful comparison, use a product with current compatible offers. The automated tests use a separate database. Run `.\.venv\Scripts\python.exe -m pytest -q backend/tests/test_procurement.py` from the project root.

## Disruptions and agent activity

Install the backend requirements and apply migration `0006` from the repository root before starting the API. Set the server-side Groq key as described under [delivery schedules](#review-delivery-schedules). Use the same backend port for Uvicorn and the frontend's `NEXT_PUBLIC_API_BASE_URL`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest -q backend\tests
```

Open **Disruptions** or choose **Refresh** to scan current records. Managers and administrators can choose **Run analysis**, review the supporting evidence and approve or reject a recommendation. Analysts can view results. **Agent Activity** shows the latest 100 saved reviews, including historical snapshots and decision timestamps. A decision records the buyer's assessment. Order changes and supplier contact require separate action.

| Endpoint under `/api/v1/disruptions` | Purpose |
| --- | --- |
| GET collection | Current exceptions and any matching review |
| POST `/analyze` | Submit the case fingerprint from the collection and run the graph |
| GET `/activity` | Recent analysis snapshots and decisions |
| POST `/{review_id}/decision` | Submit a decision of `approved` or `rejected` |

The detector uses the UTC calendar day, active inventory and open confirmed, shipped or partially delivered orders. It flags missing dates or warehouses, overdue deliveries, depleted stock, safety and reorder thresholds, and projected depletion strictly before the next dated delivery. The coverage check uses current demand and outstanding lines for the same product, warehouse and synthetic status. Missing delivery dates represent gaps in evidence. The scan runs on demand.

LangGraph coordinates rules-based triage, impact analysis and recommendation. Groq receives the category, priority, synthetic marker, evidence gaps and operational flags or relative counts. The recommendation step also receives the impact summary. Agent prompts can include matching Groq-enabled [document passages](#document-retrieval). Each stage displays its source. A failed impact call uses local guidance for both remaining stages. A failed recommendation call falls back for that stage. Generated guidance requires buyer review.

Identical evidence reuses its saved review, including any fallback. Changed evidence requires a fresh analysis. Resolved cases leave the current list and retain their history. A stale decision or repeated approval returns HTTP 409. Browser verification can use the two synthetic confirmed orders with missing schedules on a fresh seeded database.

## Review delivery schedules

In **Orders**, open a draft or active order as an administrator or procurement manager and choose **Review schedule**. The authenticated request uses `POST /api/v1/orders/{id}/review?expected_version={version}`. Reload the order if its version changed.

FastAPI flags missing, current and past due dates and distinguishes past draft dates from overdue deliveries. It compares the planned window to the supplier's median order-to-completion days once three earlier orders qualify. History includes unarchived deliveries completed before the order date, with synthetic and operational records kept separate. The comparison spans products and uses current database records. A flag prompts buyer review. Historical SCMS data stays local.

For optional advice, set the Groq key in the backend PowerShell session before starting FastAPI. Use a [Groq API key](https://console.groq.com/keys).

```powershell
$env:GROQ_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Groq API key' -AsSecureString)).Password
$env:GROQ_MODEL = 'openai/gpt-oss-20b'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Each requested review sends Groq the workflow status, synthetic indicator, schedule flags, relative day counts, prior order count and median duration. A successful response appears under **Groq suggestion**. Without a key or when Groq fails, local checks remain available. The buyer controls all order changes.

## Initialize the development database

Use Python 3.12 or newer and run these commands from the repository root in PowerShell. With `DATABASE_URL` unset, the commands use the ignored SQLite file at `data/supplyguard.db`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m backend.database
.\.venv\Scripts\python.exe -m backend.seed
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m pytest -q backend\tests
```

`backend.database` runs a connectivity query and exits with a nonzero status on failure. The FastAPI health endpoint measures API liveness independently.

The seed command is optional. Run it against a development or test database. It inserts explicitly synthetic users, suppliers, products, quotes, stock, and purchase orders. A full run against an empty migrated database inserts 25 rows, including three inventory opening snapshots and two order status events. Reruns insert missing rows by stable keys and preserve existing values. The source is the deterministic fixture in `backend/seed.py` for development and tests only.

To use PostgreSQL, create an empty database and set `DATABASE_URL` in the same PowerShell session before running Alembic and the connectivity check.

```powershell
$env:DATABASE_URL = 'postgresql+psycopg://supplyguard:replace_me@127.0.0.1:5432/supplyguard'
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m backend.database
```

Replace the placeholder with the URL-encoded password for your local role. Plain `postgresql://` URLs also select psycopg. Use [the architecture document](docs/architecture.md) for the schema and database boundaries.

## Run the frontend on Windows

Start FastAPI on port 8000 as shown above. Open a second PowerShell window at the repository root.

```powershell
Set-Location -LiteralPath frontend
if (-not (Test-Path -LiteralPath .env.local)) {
    Copy-Item -LiteralPath .env.example -Destination .env.local
}
npm.cmd ci
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

Set `NEXT_PUBLIC_API_BASE_URL` in `.env.local` as needed. The default API URL is `http://127.0.0.1:8000`. Restart the dev server after changing it. Set the URL before building for production because Next.js includes it in the browser bundle at build time.

Open [SupplyGuard AI](http://127.0.0.1:3000/). The dashboard calls `GET /api/v1/health` from the browser on load, every 30 seconds, and when you click **Check again**. If you use a different frontend origin, add it to `SUPPLYGUARD_CORS_ORIGINS` before starting FastAPI.

From `frontend/`, run the frontend checks and optionally serve the production build.

```powershell
npm.cmd ls --depth=0
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
npm.cmd start -- --hostname 127.0.0.1 --port 3000
```

Stop the dev server before starting the production server on the same port.

[Architecture](docs/architecture.md) describes component interactions and the module layout. [Development plan](DEVELOPMENT_PLAN.md) defines the scope and exit criteria for each phase.

## Analytics and reports

Start the current backend and frontend using the normal workspace launcher. No new dependencies, database migration or Groq key are required for reporting. Sign in and open [Analytics](http://127.0.0.1:3000/analytics). Choose operational, synthetic or combined data. Open any card to inspect [Reports](http://127.0.0.1:3000/reports) with the same source filter. Search matches any visible field. Download CSV exports all matching rows across pages. Refresh fetches a new snapshot and clears local search.

The authenticated read-only endpoints are `GET /api/v1/analytics` and `GET /api/v1/reports?section=orders`. Both accept `source=all|operational|synthetic`. Supported sections and definitions follow.

| Section | Scope |
| --- | --- |
| inventory | Active product and warehouse balances. Low or depleted includes low, critical and out. Unassessed balances lack configured thresholds. |
| suppliers | Active and inactive supplier accounts with recorded capacity. |
| orders | Non-archived orders. Open includes confirmed, shipped and partially delivered. Values include every ordered unit at its line price, grouped by currency, including units already received. Overdue requires a due date before today in UTC. |
| disruptions | Current detection results and internal decisions matching the current evidence fingerprint. |
| negotiations | All saved drafts by internal decision. Analysts see only grouped counts by decision and source. Approval does not imply supplier acceptance. |
| agent-activity | Persisted disruption review steps and one negotiation step per draft, grouped by provider. Timestamps reflect workflow creation. Unsaved calls and document queries are outside this count. |

Reports exclude document text, prompts, generated messages and user details. The browser loads the selected report into memory for filtering, pagination and CSV creation. Use server-side pagination and streaming before scaling to large histories.

Run ` .\.venv\Scripts\python.exe -m pytest backend/tests/test_reporting.py -q` from the repository root. For browser verification, use an isolated seeded database, run an analysis and create a negotiation draft. Check activity, drill into orders, search for a single order and compare the CSV against its lines. Switch to operational-only data to verify synthetic records disappear.
