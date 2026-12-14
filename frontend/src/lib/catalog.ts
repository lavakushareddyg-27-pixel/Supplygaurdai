export type Directory = "suppliers" | "products";
export type Resource = Directory | "supplier-products" | "quotations";
export type RecordStatus = "active" | "inactive" | "expired";

export const catalogs = {
  suppliers: { title: "Suppliers", singular: "supplier" },
  products: { title: "Products", singular: "product" },
  "supplier-products": { title: "Product links", singular: "product link" },
  quotations: { title: "Quotations", singular: "quotation" },
};

export type CatalogRow = {
  id: number;
  is_active: boolean;
  is_synthetic: boolean;
  status: RecordStatus;
  name?: string;
  code?: string;
  contact_email?: string | null;
  capacity?: number | null;
  product_count?: number;
  sku?: string;
  unit_of_measure?: string;
  supplier_count?: number;
  available_quantity?: number | null;
  supplier_id?: number;
  product_id?: number;
  supplier_name?: string;
  product_name?: string;
  supplier_sku?: string;
  supplier_code?: string;
  product_sku?: string;
  lead_time_days?: number | null;
  effective_capacity?: number | null;
  supplier_product_id?: number;
  quote_number?: string;
  currency?: string;
  unit_price?: string;
  minimum_quantity?: number;
  quoted_on?: string;
  valid_until?: string | null;
};

export type Results = { items: CatalogRow[]; total: number; page: number; page_size: number };
export type Scope = { field: "supplier_id" | "product_id" | "supplier_product_id"; id: number; name: string };
export type Operation = "add" | "view" | "edit" | "deactivate";
export type Payload = Record<string, string | number | boolean | null>;

export function recordName(row: CatalogRow) {
  return row.name ?? row.quote_number ?? (row.supplier_name + " · " + row.product_name);
}

export function days(value?: number | null) {
  return value == null ? "Not recorded" : value + (value === 1 ? " day" : " days");
}

export function available(row: CatalogRow) {
  return row.available_quantity == null ? "Not recorded" :
    row.available_quantity.toLocaleString() + " " + row.unit_of_measure;
}

export function price(row: CatalogRow) {
  return row.currency + " " + row.unit_price;
}

export function formatDate(value?: string | null) {
  if (!value) return "No expiry";
  return new Date(value).toLocaleDateString("en-GB", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
  });
}

export async function catalogRequest<T>(path: string, method = "GET", data?: object, signal?: AbortSignal): Promise<T> {
  const timeout = AbortSignal.timeout(path === "disruptions/analyze" ? 35_000 : 12_000);
  const response = await fetch("/api/catalog/" + path, {
    method,
    body: data ? JSON.stringify(data) : undefined,
    headers: { "Content-Type": "application/json", "X-SupplyGuard": "workspace" },
    cache: "no-store",
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  });
  if (response.status === 401) {
    window.location.replace("/login");
    throw new Error("Please sign in again.");
  }
  if (response.status === 204) return undefined as T;
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}));
    if (Array.isArray(detail) && detail.length) {
      const issue = detail[0];
      const field = String(issue.loc.at(-1)).replaceAll("_", " ");
      throw new Error(field + " — " + issue.msg.replace(/^Value error, /, ""));
    }
    const area = ["analytics", "reports", "disruptions", "negotiations", "procurement", "inventory", "orders"].find(name => path.startsWith(name)) ?? "the catalog";
    throw new Error(typeof detail === "string" ? detail : "Could not reach " + area + ". Please try again.");
  }
  return response.json();
}
