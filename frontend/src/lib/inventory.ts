export const risks = {
  healthy: "Healthy", low: "Reorder due", critical: "Critical", out: "Out of stock",
  unassessed: "No thresholds", archived: "Archived",
};
export const movements = {
  receipt: "Receipt", withdrawal: "Withdrawal", reservation: "Reservation",
  release: "Release", adjustment: "Adjustment",
};
export const kinds = { ...movements, opening: "Opening balance", planning: "Planning update",
  archive: "Archive", restore: "Restore" };

type Balance = {
  id: number;
  product_id: number;
  product_name: string;
  sku: string;
  warehouse_code: string;
  unit_of_measure: string;
  is_synthetic: boolean;
  version: number;
  on_hand: number;
  reserved: number;
  available: number;
  daily_demand: string | null;
  demand_source: "simulated" | "observed" | null;
  safety_stock: number | null;
  reorder_level: number | null;
};

export type Stock = Balance & {
  is_active: boolean;
  risk: keyof typeof risks;
  low_stock: boolean;
  coverage_days: string | null;
  estimated_stockout: string | null;
};

export type Entry = Balance & {
  inventory_id: number;
  kind: keyof typeof kinds;
  on_hand_delta: number;
  reserved_delta: number;
  note: string | null;
  actor_name: string | null;
  created_at: string;
};

export type Page<T> = { items: T[]; total: number; page: number; page_size: number };
export type Summary = {
  active_records: number; warehouses: number; low_stock: number; out_of_stock: number;
  synthetic_records: number; unassessed: number;
};
export type StockPage = Page<Stock> & { summary: Summary; as_of: string };
export type Panel = { mode: "add" } | { mode: "details" | "move" | "plan" | "archive" | "restore"; row: Stock };

export function amount(value: number | string | null) {
  return value == null ? "Not set" : Number(value).toLocaleString("en-US", { maximumFractionDigits: 4 });
}

export function signed(value: number) {
  return value > 0 ? "+" + amount(value) : amount(value);
}

export function coverage(row: Stock) {
  if (row.coverage_days == null) return row.daily_demand == null ? "No demand set" : "Zero demand";
  if (Number(row.coverage_days) === 0 && row.available > 0) return "<0.01 days";
  return amount(row.coverage_days) + (Number(row.coverage_days) === 1 ? " day" : " days");
}

export function timestamp(raw: string) {
  const utc = /Z|[+-]\d\d:\d\d$/.test(raw) ? raw : raw + "Z";
  return new Date(utc).toLocaleString("en-GB", {
    timeZone: "UTC", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}
