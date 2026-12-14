export const statuses = {
  draft: "Draft", confirmed: "Confirmed", shipped: "Shipped", partially_delivered: "Partially Delivered",
  delivered: "Delivered", cancelled: "Cancelled",
};
export type Status = keyof typeof statuses;
export type Order = {
  id: number; order_number: string; supplier_id: number; supplier: string; currency: string;
  ordered_on: string; expected_delivery: string | null; actual_delivery: string | null;
  warehouse_code: string | null; status: Status; version: number; is_synthetic: boolean;
  is_archived: boolean; total: string; item_count: number; overdue: boolean;
};
export type Line = {
  id: number; line_number: number; product_id: number; product_name: string; sku: string;
  quotation_id: number | null; quantity: number; received_quantity: number; unit_price: string; subtotal: string;
};
export type OrderDetail = Order & {
  items: Line[];
  status_history: { id: number; status: Status; note: string | null; created_at: string }[];
  receipts: { id: number; reference: string; delivered_on: string; warehouse_code: string;
    items: { item_id: number; quantity: number; inventory_transaction_id: number }[] }[];
};

export function money(currency: string, value: string) {
  const [whole, fraction] = value.split(".");
  return currency + " " + whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + (fraction ? "." + fraction : "");
}
