import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, Ban, ChevronLeft, ChevronRight, Pencil, X } from "lucide-react";
import {
  available, catalogRequest, catalogs, days, formatDate, price, recordName,
  type CatalogRow, type Operation, type Payload, type Resource, type Results, type Scope,
} from "@/lib/catalog";
import { useCatalog } from "./use-catalog";

type Browse = (resource: Resource, filter: Scope) => void;

function Related({ resource, filter, browse }: {
  resource: Resource; filter: Scope; browse: Browse;
}) {
  const params = new URLSearchParams({ [filter.field]: String(filter.id), page_size: "3" });
  if (resource === "quotations") {
    params.set("sort", "quoted_on");
    params.set("direction", "desc");
  }
  const { data, error, reload } = useCatalog<Results>(resource + "?" + params);
  return (
    <section className="cat-related">
      <header>
        <h3>{catalogs[resource].title}</h3>
        {!!data?.total && <button onClick={() => browse(resource, filter)}>
          View all ({data.total}) <ArrowRight size={15} />
        </button>}
      </header>
      {error ? <p role="alert">{error} <button onClick={reload}>Retry</button></p> :
        !data ? <p role="status">Loading…</p> : !data.items.length ? <p>No records yet.</p> :
        data.items.map(item => (
          <div className="cat-related-row" key={item.id}>
            <div>
              <strong>{filter.field === "product_id" ? item.supplier_name : item.product_name}</strong>
              {item.is_synthetic && <span className="cat-synthetic">Synthetic</span>}
              <p>{item.quote_number ?? item.supplier_sku} · {item.quote_number
                ? formatDate(item.valid_until) : "Lead time · " + days(item.lead_time_days)}</p>
            </div>
            <div>
              <strong>{item.quote_number ? price(item) : "Available · " + available(item)}</strong>
              <p className="capitalize">{item.status}</p>
            </div>
          </div>
        ))}
    </section>
  );
}

function Details({ resource, row, browse }: { resource: Resource; row: CatalogRow; browse: Browse }) {
  const details: [string, string | number | null | undefined][] = [];
  if (resource === "suppliers") {
    details.push(["Supplier code", row.code], ["Contact email", row.contact_email],
      ["Capacity per order", row.capacity], ["Active products", row.product_count]);
  } else if (resource === "products") {
    details.push(["Product SKU", row.sku], ["Unit of measure", row.unit_of_measure],
      ["Available stock", available(row)], ["Active suppliers", row.supplier_count]);
  } else {
    details.push(["Supplier", row.supplier_name], ["Supplier SKU", row.supplier_sku],
      ["Product", row.product_name], ["Product SKU", row.product_sku],
      ["Available stock", available(row)], ["Delivery lead time", days(row.lead_time_days)],
      ["Capacity per order", row.effective_capacity]);
    if (resource === "quotations") {
      details.push(["Unit price", price(row)], ["Minimum quantity", row.minimum_quantity],
        ["Quoted on", formatDate(row.quoted_on)], ["Expires", formatDate(row.valid_until)]);
    }
  }
  const filter: Scope = {
    field: resource === "suppliers" ? "supplier_id" : resource === "products" ? "product_id" : "supplier_product_id",
    id: row.id, name: recordName(row),
  };
  return (
    <>
      <dl className="cat-details">
        {details.map(([key,value]) => <div key={key}><dt>{key}</dt><dd>{value ?? "Not recorded"}</dd></div>)}
      </dl>
      {(resource === "products" || resource === "suppliers") &&
        <Related resource="supplier-products" filter={filter} browse={browse} />}
      {resource !== "quotations" && <Related resource="quotations" filter={filter} browse={browse} />}
    </>
  );
}

export function RecordPicker({ resource, name, label, onPick }: {
  resource: Resource; name: string; label: string; onPick?: (id: string) => void;
}) {
  const [q, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({ q, status: "active", page: String(page), page_size: "25" });
  const { data, error, reload } = useCatalog<Results>(resource + "?" + params);
  return (
    <div className="cat-picker">
      <label htmlFor={name}>{label}</label>
      <input type="search" aria-label={"Find " + label} placeholder={"Search " + catalogs[resource].title.toLowerCase()}
        value={q} maxLength={160} onChange={event => { setQuery(event.target.value); setPage(1); onPick?.(""); }} />
      <select key={params.toString()} id={name} required name={name} defaultValue=""
        onChange={event => onPick?.(event.target.value)}>
        <option value="">{error ? "Unavailable" : !data ? "Loading…" :
          data.items.length ? "Select " + label.toLowerCase() : "No matching active records"}</option>
        {data?.items.map(row => (
          <option key={row.id} value={row.id}>
            {recordName(row)} · {row.code ?? row.sku ?? row.supplier_sku}{row.is_synthetic ? " (Synthetic)" : ""}
          </option>
        ))}
      </select>
      {error && <button type="button" onClick={reload}>{error} Retry</button>}
      {data && data.total > 25 && <div className="cat-picker-pages">
        <button type="button" disabled={page === 1} aria-label={"Previous " + label} onClick={() => { setPage(page-1); onPick?.(""); }}><ChevronLeft size={16} /></button>
        {page} / {Math.ceil(data.total/25)}
        <button type="button" disabled={page*25 >= data.total} aria-label={"Next " + label} onClick={() => { setPage(page+1); onPick?.(""); }}><ChevronRight size={16} /></button>
      </div>}
    </div>
  );
}

function Fields({ resource, row }: { resource: Resource; row?: CatalogRow }) {
  const today = new Date().toISOString().slice(0,10);
  const capacity = <label>Capacity per order (optional)
    <input name="capacity" type="number" min="1" max="2147483647" defaultValue={row?.capacity ?? ""} />
  </label>;
  switch (resource) {
    case "suppliers": return <>
      <label>Supplier name<input name="name" maxLength={160} defaultValue={row?.name} required /></label>
      <label>Supplier code<input name="code" maxLength={40} defaultValue={row?.code} required /></label>
      <label>Contact email (optional)<input name="contact_email" type="email" maxLength={254} defaultValue={row?.contact_email ?? ""} /></label>
      {capacity}
    </>;
    case "products": return <>
      <label>Product name<input name="name" maxLength={160} defaultValue={row?.name} required /></label>
      <label>Product SKU<input name="sku" maxLength={60} defaultValue={row?.sku} required /></label>
      <label>Unit of measure<input name="unit_of_measure" maxLength={20} defaultValue={row?.unit_of_measure ?? "each"} required /></label>
    </>;
    case "supplier-products": return <>
      {!row && <>
        <RecordPicker name="supplier_id" resource="suppliers" label="Supplier" />
        <RecordPicker name="product_id" resource="products" label="Product" />
      </>}
      <label>Supplier SKU<input name="supplier_sku" maxLength={60} defaultValue={row?.supplier_sku} required /></label>
      {capacity}
      <label>Delivery lead time in days (optional)
        <input name="lead_time_days" type="number" min="0" max="2147483647" defaultValue={row?.lead_time_days ?? ""} />
      </label>
    </>;
    case "quotations": return <>
      {!row && <RecordPicker name="supplier_product_id" resource="supplier-products" label="Product link" />}
      <label>Quotation number<input name="quote_number" required maxLength={60} defaultValue={row?.quote_number} /></label>
      <div className="cat-pair">
        <label>Unit price<input name="unit_price" type="number" min="0.0001" max="99999999.9999" step="0.0001" required defaultValue={row?.unit_price} /></label>
        <label>Currency<input name="currency" placeholder="ISO code" pattern="[a-zA-Z]{3}" maxLength={3} required defaultValue={row?.currency} /></label>
      </div>
      <label>Minimum quantity<input name="minimum_quantity" type="number" min="1" max="2147483647" required defaultValue={row?.minimum_quantity ?? 1} /></label>
      <div className="cat-pair">
        <label>Quoted on<input name="quoted_on" type="date" max={today} required defaultValue={row?.quoted_on ?? today} /></label>
        <label>Expiry (optional)<input name="valid_until" type="date" min={today} defaultValue={row?.valid_until ?? ""} /></label>
      </div>
    </>;
  }
}

type DialogProps = {
  operation: Operation; resource: Resource; row?: CatalogRow; canManage: boolean;
  close: () => void; change: (operation: Operation, row: CatalogRow) => void;
  saved: (message: string) => void; browse: Browse;
};

const numericFields = new Set(["supplier_id","product_id","supplier_product_id","capacity","lead_time_days","minimum_quantity"]);

export function CatalogDialog({ resource, operation, row, close, saved, canManage, change, browse }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const singular = catalogs[resource].singular;
  const remove = operation === "deactivate";
  const title = { edit: "Edit ", add: "Add ", deactivate: "Deactivate ", view: "View " }[operation] + singular;

  useEffect(() => {
    const current = dialog.current!;
    current.showModal();
    return () => current.close();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const payload: Payload = {};
    for (const [key, field] of new FormData(event.currentTarget)) {
      const value = String(field).trim();
      payload[key] = !value ? null : numericFields.has(key) ? Number(value) : value;
    }
    setBusy(true);
    setError("");
    try {
      const path = resource + (row ? "/" + row.id : "");
      const result = await catalogRequest<CatalogRow | undefined>(
        path, remove ? "DELETE" : row ? "PATCH" : "POST", remove ? undefined : payload,
      );
      const name = recordName(result ?? row!);
      saved(name + (remove ? " deactivated." : row ? " updated." : " added."));
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Unable to save. Please retry.");
      setBusy(false);
    }
  }

  return (
    <dialog className="catalog-dialog" ref={dialog} aria-labelledby="cat-title"
      onCancel={(event) => { event.preventDefault(); if (!busy) close(); }}>
      <header className="cat-dialog-heading">
        <h2 id="cat-title">{title}</h2>
        <button aria-label="Close" disabled={busy} onClick={close}><X size={20} /></button>
      </header>
      {row && <div className="cat-summary">
        <strong>{recordName(row)}</strong>
        {row.is_synthetic && <span className="cat-synthetic">Synthetic</span>}
        <span className={"cat-status " + row.status}>{row.status}</span>
      </div>}
      {operation === "view" && row ? (
        <>
          <div className="cat-body"><Details resource={resource} row={row} browse={browse} /></div>
          {row.is_active && canManage && <footer>
            <button className="cat-danger-link" onClick={() => change("deactivate", row)}><Ban size={16} /> Deactivate</button>
            <button className="cat-primary" onClick={() => change("edit", row)}><Pencil size={16} />Edit {singular}</button>
          </footer>}
        </>
      ) : (
        <form onSubmit={submit}>
          <div className="cat-body">
            {remove ? <p>Deactivating this {singular} keeps its history and prevents further edits.
              {resource === "supplier-products" ? " Its quotations will also be deactivated." :
                resource !== "quotations" && " Its product links and quotations will also be deactivated."}</p> :
              <Fields resource={resource} row={row} />}
            {error && <p className="cat-error" role="alert">{error}</p>}
          </div>
          <footer>
            <button type="button" className="cat-secondary" disabled={busy} onClick={close}>Cancel</button>
            <button type="submit" className={remove ? "cat-danger" : "cat-primary"} disabled={busy}>
              {busy ? "Saving…" : remove ? "Deactivate" : row ? "Save changes" : title}
            </button>
          </footer>
        </form>
      )}
    </dialog>
  );
}
