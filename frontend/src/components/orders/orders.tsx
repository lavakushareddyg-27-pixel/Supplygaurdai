"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ClipboardList, Eye, Plus, Search, X } from "lucide-react";
import { useCatalog } from "@/components/catalog/use-catalog";
import { Pager, Placeholder } from "@/components/inventory/records";
import { catalogRequest, formatDate, type Payload } from "@/lib/catalog";
import { type Page } from "@/lib/inventory";
import { money, statuses, type Line, type Order, type OrderDetail, type Status } from "@/lib/orders";
import { HeaderFields, LineFields, ReceiptFields } from "./order-form";
import { OrderReview } from "./order-review";
import "../catalog/catalog.css";
import "./orders.css";

type Mode = "details" | "header" | "line" | "remove" | "receipt" | "transition" | "archive";
type Action = { mode: Mode; line?: Line; status?: Status };
type Sort = "ordered_on" | "order_number" | "expected_delivery" | "supplier" | "status";

function StatusBadge({ status }: { status: Status }) {
  return <span className={"cat-status po-status " + status}>{statuses[status]}</span>;
}

function date(value: string | null) {
  return value ? formatDate(value) : "Not recorded";
}

export function Orders({ canManage }: { canManage: boolean }) {
  const [panel, open] = useState<number | "new">();
  const [message, notice] = useState("");
  const [q, search] = useState("");
  const [status, filter] = useState("");
  const [delivery, filterDelivery] = useState("");
  const [sort, sorting] = useState("ordered_on:desc");
  const [page, go] = useState(1);
  const [size, resize] = useState(10);
  const [field, direction] = sort.split(":");
  const params = new URLSearchParams({ q, page: String(page), page_size: String(size), sort: field, direction });
  if (status) params.set("status", status);
  if (delivery === "archived") params.set("archived", "true");
  if (delivery === "overdue") params.set("overdue", "true");
  const { data, error, reload } = useCatalog<Page<Order>>("orders?" + params);
  const options: [Sort, string][] = [["ordered_on", "Order date"], ["expected_delivery", "Expected delivery"],
    ["order_number", "Order number"], ["supplier", "Supplier"], ["status", "Status"]];
  return <div className="catalog po">
    <div className="catalog-header"><h1>Purchase orders</h1>
      {canManage ? <button className="cat-primary" onClick={() => open("new")}><Plus size={17}/>New order</button> :
        <span className="read-only"><Eye size={16}/>Read only</span>}
    </div>
    <p className="po-intro">Track supplier orders, scheduled deliveries, and stock receipts. Overdue means the expected delivery date has passed.</p>
    {message && <div className="cat-notice" role="status">{message}<button aria-label="Dismiss" onClick={() => notice("")}><X size={16}/></button></div>}
    <section className="surface catalog-list">
      <div className="cat-toolbar">
        <label className="cat-search"><Search size={17}/><input type="search" aria-label="Search orders"
          maxLength={160} placeholder="Order, supplier, product or warehouse" value={q} onChange={e => { search(e.target.value); go(1); }}/></label>
        <select aria-label="Order status" value={status} onChange={e => { filter(e.target.value); go(1); }}>
          <option value="">All statuses</option>{Object.entries(statuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <select aria-label="Delivery filter" value={delivery} onChange={e => { filterDelivery(e.target.value); go(1); }}>
          <option value="">Current orders</option><option value="overdue">Overdue only</option><option value="archived">Archived orders</option>
        </select>
        <select aria-label="Sort orders" value={sort} onChange={e => { sorting(e.target.value); go(1); }}>
          {options.flatMap(([key,label]) => [<option key={key+":desc"} value={key+":desc"}>{label} ↓</option>,
            <option key={key+":asc"} value={key+":asc"}>{label} ↑</option>])}
        </select>
      </div>
      {!data ? <Placeholder error={error} reload={reload} label="Loading orders…"/> : !data.items.length ?
        <div className="cat-placeholder"><ClipboardList size={24}/>No matching orders
          {(q || status || delivery) && <button onClick={() => { search(""); filter(""); filterDelivery(""); go(1); }}>Clear filters</button>}</div> : <>
        <div className="cat-scroll"><table aria-label="Purchase orders">
          <thead><tr>{["Order", "Supplier", "Ordered", "Expected", "Status", "Total", "Actions"].map(s => <th key={s}>{s}</th>)}</tr></thead>
          <tbody>{data.items.map(row => <tr key={row.id}>
            <td><div className="cat-identity"><div><button onClick={() => open(row.id)}>{row.order_number}</button>
              <div className="cat-sub">{row.item_count} {row.item_count === 1 ? "line" : "lines"} {row.is_synthetic && <span className="cat-synthetic">Synthetic</span>}</div>
            </div></div></td>
            <td data-label="Supplier">{row.supplier}</td><td data-label="Ordered">{date(row.ordered_on)}</td>
            <td data-label="Expected">{date(row.expected_delivery)}{row.overdue && <small className="po-overdue">Overdue</small>}</td>
            <td data-label="Status"><StatusBadge status={row.status}/></td>
            <td data-label="Total"><strong className="po-money">{money(row.currency,row.total)}</strong></td>
            <td className="cat-actions"><div><button aria-label={"View " + row.order_number} onClick={() => open(row.id)}><Eye size={17}/></button></div></td>
          </tr>)}</tbody>
        </table></div>
        <Pager data={data} go={go} resize={n => { resize(n); go(1); }}/>
      </>}
    </section>
    {panel !== undefined && <OrderDialog key={panel} id={panel} canManage={canManage} close={() => open(undefined)}
      updated={(text, next) => {
        notice(text);
        if (next !== undefined) open(next);
        go(1);
        reload();
      }}/>}
  </div>;
}

function OrderDialog({ id, canManage, close, updated }: {
  id: number | "new"; canManage: boolean; close: () => void; updated: (message: string, next?: number) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [action, setAction] = useState<Action>({ mode: id === "new" ? "header" : "details" });
  const [saving, busy] = useState(false);
  const [error, fail] = useState("");
  const path = id === "new" ? "orders" : "orders/" + id;
  const info = useCatalog<OrderDetail>(id === "new" ? null : path);
  const order = id === "new" ? undefined : info.data;
  const { mode, line, status } = action;
  const scheduleOnly = !!order && order.status !== "draft";
  const titles = { details: order?.order_number ?? "Order details", header: id === "new" ? "New purchase order" :
    scheduleOnly ? "Set receiving schedule" : "Edit purchase order", line: line ? "Edit line" : "Add line",
    receipt: "Record delivery", remove: "Remove line", archive: "Archive order", transition: status ? statuses[status] : "Change status" };
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);
  function choose(next: Action) {
    fail("");
    setAction(next);
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canManage || saving) return;
    const fields = new FormData(e.currentTarget);
    const values: Payload = {};
    const receipts = [];
    for (const [key, entry] of fields) {
      const value = String(entry).trim();
      if (key.startsWith("received_")) {
        if (value) receipts.push({item_id: Number(key.slice(9)), quantity: Number(value)});
      } else {
        values[key] = ["quantity", "supplier_id", "product_id", "quotation_id"].includes(key) ? (value ? Number(value) : null) : value;
      }
    }
    if (order) values.expected_version = order.version;
    busy(true);
    fail("");
    try {
      let next;
      if (mode === "header") next = await catalogRequest<OrderDetail>(path, order ? "PATCH" : "POST", values);
      if (mode === "line") await catalogRequest(path + "/items" + (line ? "/" + line.id : ""), line ? "PATCH" : "POST", values);
      if (mode === "remove") await catalogRequest(path + "/items/" + line!.id + "?expected_version=" + order!.version, "DELETE");
      if (mode === "archive") await catalogRequest(path + "?expected_version=" + order!.version, "DELETE");
      if (mode === "transition") await catalogRequest(path + "/status", "POST", { ...values, status: status! });
      if (mode === "receipt") {
        if (!receipts.length) throw new Error("Enter the quantity received on at least one line.");
        await catalogRequest(path + "/receipts", "POST", { ...values, items: receipts });
      }
      updated(mode === "receipt" ? "Delivery recorded. Inventory updated." : "Purchase order updated.", id === "new" ? next?.id : undefined);
      if (mode === "archive") close();
      else { choose({mode:"details"}); info.reload(); }
    } catch (issue) {
      fail(issue instanceof Error ? issue.message : "Unable to save this change.");
    } finally { busy(false); }
  }

  return <dialog ref={dialog} className="catalog-dialog po-dialog" aria-labelledby="po-title"
    onCancel={event => { event.preventDefault(); if (!saving) close(); }}>
    <header className="cat-dialog-heading"><h2 id="po-title">{titles[mode]}</h2>
      <button aria-label="Close" disabled={saving} onClick={close}><X size={20}/></button></header>
    {order && <div className="cat-summary"><strong>{order.supplier}</strong>
      {order.is_synthetic && <span className="cat-synthetic">Synthetic</span>}<StatusBadge status={order.status}/></div>}
    {mode === "details" && (!order ? <Placeholder error={info.error} reload={info.reload} label="Loading order…"/> :
      <div className="cat-body"><OrderContents order={order} write={canManage && !order.is_archived} choose={choose}/></div>)}
    {mode !== "details" && <form key={mode + (line?.id ?? "")} onSubmit={submit}>
      <div className="cat-body">
        {mode === "header" && <HeaderFields order={order} scheduleOnly={scheduleOnly}/>}
        {mode === "line" && order && <LineFields order={order} line={line}/>}
        {mode === "receipt" && order && <ReceiptFields order={order}/>}
        {mode === "remove" && <p>Remove {line?.product_name} from this draft?</p>}
        {mode === "archive" && <p>Archive this order? Its record and status history will remain available in the Archived orders filter.</p>}
        {mode === "transition" && <p>Change {order?.order_number} to {status && statuses[status]}?</p>}
        {error && <div className="cat-error" role="alert">{error}
          {order && <button type="button" onClick={() => { choose({mode:"details"}); info.reload(); }}>Refresh order</button>}
        </div>}
      </div>
      <footer><button type="button" className="cat-secondary" onClick={() => id === "new" ? close() : choose({mode:"details"})}
        disabled={saving}>Back</button><button type="submit" className="cat-primary" disabled={saving}>
          {saving ? "Saving…" : mode === "receipt" ? "Post receipt" : mode === "archive" ? "Archive" : mode === "remove" ? "Remove line" : "Save"}</button></footer>
    </form>}
  </dialog>;
}

function OrderContents({ order, write, choose }: { order: OrderDetail; write: boolean; choose: (action: Action) => void }) {
  const draft = order.status === "draft";
  const canReceive = ["shipped", "partially_delivered"].includes(order.status);
  const schedule = !!order.expected_delivery && !!order.warehouse_code;
  return <>
    <dl className="cat-details">
      <div><dt>Ordered</dt><dd>{date(order.ordered_on)}</dd></div>
      <div><dt>Expected delivery</dt><dd>{date(order.expected_delivery)} {order.overdue && <span className="po-overdue">Overdue</span>}</dd></div>
      <div><dt>Actual delivery complete</dt><dd>{date(order.actual_delivery)}</dd></div>
      <div><dt>Warehouse</dt><dd>{order.warehouse_code ?? "Not recorded"}</dd></div>
      <div><dt>Order total</dt><dd>{money(order.currency,order.total)}</dd></div>
      <div><dt>Record</dt><dd>{order.is_archived ? "Archived" : "Version " + order.version}</dd></div>
    </dl>
    {write && <div className="po-controls">
      {draft && <><button className="cat-secondary" onClick={() => choose({mode:"header"})}>Edit order</button>
        <button className="cat-primary" onClick={() => choose({mode:"transition",status:"confirmed"})}>Confirm order</button></>}
      {!schedule && ["confirmed", "shipped"].includes(order.status) &&
        <button className="cat-primary" onClick={() => choose({mode:"header"})}>Set receiving schedule</button>}
      {order.status === "confirmed" && schedule && <button className="cat-primary"
        onClick={() => choose({mode:"transition",status:"shipped"})}>Mark shipped</button>}
      {canReceive && schedule && <button className="cat-primary" onClick={() => choose({mode:"receipt"})}>Record delivery</button>}
      {["draft","confirmed"].includes(order.status) &&
        <button className="cat-secondary" onClick={() => choose({mode:"transition", status:"cancelled"})}>Cancel order</button>}
      {["draft","cancelled"].includes(order.status) &&
        <button className="cat-secondary" onClick={() => choose({mode:"archive"})}>Archive</button>}
    </div>}
    {write && !["delivered", "cancelled"].includes(order.status) &&
      <OrderReview key={order.version} order={order}/>}
    <section className="cat-related po-lines">
      <header><h3>Order lines</h3>{write && draft && <button onClick={() => choose({mode:"line"})}><Plus size={16}/>Add line</button>}</header>
      {!order.items.length && <p>No products added.</p>}
      {order.items.map(line => <article key={line.id}>
        <div><strong>{line.product_name}</strong><p>{line.sku} · {line.quantity} ordered · {line.received_quantity} received
          {line.quotation_id && " · Quotation #" + line.quotation_id}</p></div>
        <div><strong className="po-money">{money(order.currency,line.subtotal)}</strong><p>{money(order.currency,line.unit_price)} per unit</p></div>
        {write && draft && <div className="po-line-actions">
          <button onClick={() => choose({mode:"line",line})}>Edit {line.sku}</button><button onClick={() => choose({mode:"remove",line})}>Remove {line.sku}</button>
        </div>}
      </article>)}
    </section>
    <section className="cat-related po-lines"><header><h3>Delivery receipts</h3></header>
      {!order.receipts.length && <p>No receipts recorded.</p>}
      {order.receipts.map(receipt => <article key={receipt.id}><div><strong>{receipt.reference}</strong>
        <p>{receipt.warehouse_code} · {date(receipt.delivered_on)}</p>
        <p>{receipt.items.map(line => (order.items.find(x => x.id === line.item_id)?.sku ?? "Line #" + line.item_id) + " × " + line.quantity).join(" · ")}</p>
      </div></article>)}
    </section>
    <section className="cat-related po-lines"><header><h3>Status history</h3></header>
      {order.status_history.map(event => <article key={event.id}><div><StatusBadge status={event.status}/>
        {event.note && <p>{event.note}</p>}</div><p>{date(event.created_at.slice(0,10))}</p></article>)}
    </section>
  </>;
}
