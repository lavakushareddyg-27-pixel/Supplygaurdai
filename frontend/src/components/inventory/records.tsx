import { useState } from "react";
import { ChevronLeft, ChevronRight, History, LoaderCircle } from "lucide-react";
import { type Entry, type Page, type Stock, amount, kinds, risks, signed, timestamp } from "@/lib/inventory";
import { useCatalog } from "@/components/catalog/use-catalog";

export function Risk({ row }: { row: Stock }) {
  const explanation = {
    healthy: "Available stock exceeds all configured thresholds.",
    low: "Available stock is at or below the reorder level.",
    critical: "Available stock is at or below safety stock.",
    out: "No unreserved stock is available.",
    unassessed: "No safety stock or reorder level is recorded.",
    archived: "Excluded from active stock.",
  };
  return <span className={"cat-status inv-risk " + row.risk} title={explanation[row.risk]}>{risks[row.risk]}</span>;
}

export function Placeholder({ error, reload, label = "Loading inventory…" }: {
  error?: string; reload: () => void; label?: string;
}) {
  return error ? <div role="alert" className="cat-placeholder">{error}<button onClick={reload}>Try again</button></div> :
    <div role="status" className="cat-placeholder"><LoaderCircle className="animate-spin" size={22} />{label}</div>;
}

export function Pager({ data, go, resize }: {
  data: Omit<Page<unknown>, "items">; go: (page: number) => void; resize?: (size: number) => void;
}) {
  const { page, page_size: size, total } = data;
  return <div className="cat-footer">
    <span>{(page-1)*size + 1}–{Math.min(total,page*size)} of {total}</span>
    {resize && <label>Rows <select aria-label="Rows per page" value={size} onChange={event => resize(Number(event.target.value))}>
      {[5,10,25,50].map(n => <option key={n}>{n}</option>)}
    </select></label>}
    <button aria-label="Previous page" disabled={page <= 1} onClick={() => go(page-1)}><ChevronLeft size={16}/></button>
    <button aria-label="Next page" disabled={page*size >= total} onClick={() => go(page+1)}><ChevronRight size={16}/></button>
  </div>;
}

export function Ledger({ entries, compact = false }: { entries: Entry[]; compact?: boolean }) {
  return <ol className="inv-ledger">
    {entries.map(entry => <li key={entry.id}>
      <div className="inv-event">
        <div>
          <strong>{kinds[entry.kind]}</strong>
          {entry.is_synthetic && <span className="cat-synthetic">Synthetic</span>}
        </div>
        <span>{timestamp(entry.created_at)} UTC · {entry.actor_name ?? "System"} · v{entry.version}</span>
      </div>
      {!compact && <div className="inv-event-product">
        <b>{entry.product_name}</b> · {entry.sku} · {entry.warehouse_code}
      </div>}
      <div className="inv-deltas">
        <span>On hand <b>{amount(entry.on_hand)}</b> <Delta value={entry.on_hand_delta}/></span>
        <span>Reserved <b>{amount(entry.reserved)}</b> <Delta value={entry.reserved_delta}/></span>
        <span>Available <b>{amount(entry.available)}</b> {entry.unit_of_measure}</span>
      </div>
      {(entry.kind === "planning" || entry.kind === "opening" || entry.kind === "restore") &&
        <p>Daily demand {amount(entry.daily_demand)} {entry.demand_source && "(" + entry.demand_source + ")"} · Safety stock {amount(entry.safety_stock)} · Reorder level {amount(entry.reorder_level)}</p>}
      {entry.note && <p>{entry.note}</p>}
    </li>)}
  </ol>;
}

function Delta({ value }: { value: number }) {
  return value ? <em className={value > 0 ? "inv-plus" : "inv-minus"}>({signed(value)})</em> : null;
}

export function Recent({ row }: { row: Stock }) {
  const [page, go] = useState(1);
  const { data, error, reload } = useCatalog<Page<Entry>>("inventory/" + row.id + "/transactions?page_size=4&page=" + page);
  return <section className="inv-recent">
    <h3><History size={17}/> Transaction history</h3>
    {!data ? <Placeholder error={error} reload={reload}/> :
      !data.total ? <p>No transactions yet.</p> : <>
        <Ledger entries={data.items} compact/>
        {data.total > 4 && <Pager data={data} go={go}/>}
      </>}
  </section>;
}
