import { useEffect, useRef, useState, type FormEvent } from "react";
import { Archive, ArrowLeftRight, Pencil, RotateCcw, X } from "lucide-react";
import { RecordPicker } from "@/components/catalog/dialog";
import { catalogRequest, formatDate, type Payload } from "@/lib/catalog";
import { amount, coverage, movements, type Panel, type Stock } from "@/lib/inventory";
import { Recent, Risk } from "./records";

const titles = {
  add: "Add stock record", move: "Record movement", plan: "Edit planning",
  archive: "Archive record", restore: "Restore record", details: "Stock details",
};
const limit = 2147483647;

function Details({ row }: { row: Stock }) {
  return <>
    <dl className="cat-details">
      <div><dt>Product SKU</dt><dd>{row.sku}</dd></div>
      <div><dt>Warehouse</dt><dd>{row.warehouse_code}</dd></div>
      <div><dt>On hand</dt><dd>{amount(row.on_hand)} {row.unit_of_measure}</dd></div>
      <div><dt>Reserved</dt><dd>{amount(row.reserved)}</dd></div>
      <div><dt>Available</dt><dd>{amount(row.available)}</dd></div>
      <div><dt>Daily demand</dt><dd>{amount(row.daily_demand)} {row.demand_source && "(" + row.demand_source + ")"}</dd></div>
      <div><dt>Safety stock</dt><dd>{amount(row.safety_stock)}</dd></div>
      <div><dt>Reorder level</dt><dd>{amount(row.reorder_level)}</dd></div>
      <div><dt>Coverage</dt><dd>{row.is_active ? coverage(row) : "—"}</dd></div>
      <div><dt>Estimated stockout (UTC)</dt><dd>{row.estimated_stockout ? formatDate(row.estimated_stockout) : "No estimate"}</dd></div>
    </dl>
    <Recent row={row}/>
  </>;
}

function Planning({ row }: { row?: Stock }) {
  return <>
    {!row && <>
      <RecordPicker resource="products" name="product_id" label="Product"/>
      <label>Warehouse code<input name="warehouse_code" maxLength={40} required/></label>
      <div className="cat-pair">
        <label>Opening on hand<input type="number" name="on_hand" min={0} max={limit} defaultValue="0" required/></label>
        <label>Opening reserved<input type="number" name="reserved" min={0} max={limit} defaultValue="0" required/></label>
      </div>
    </>}
    <div className="cat-pair">
      <label>Daily demand<input type="number" min={0} max="99999999.9999" step="0.0001" name="daily_demand"
        defaultValue={row?.daily_demand ?? ""} placeholder="Units per day"/></label>
      <label>Demand source<select name="demand_source" defaultValue={row?.demand_source ?? ""}>
        <option value="">Not set</option>
        <option value="simulated">Simulated</option>
        {!row?.is_synthetic && <option value="observed">Observed</option>}
      </select></label>
    </div>
    <p className="inv-hint">Set demand and its source together. Use simulated demand for synthetic products. Leave both blank if unknown.</p>
    <div className="cat-pair">
      <label>Safety stock<input type="number" min={0} max={limit} name="safety_stock" placeholder="Optional" defaultValue={row?.safety_stock ?? ""}/></label>
      <label>Reorder level<input type="number" min={0} max={limit} name="reorder_level" placeholder="Optional" defaultValue={row?.reorder_level ?? ""}/></label>
    </div>
    <p className="inv-hint">Alerts use available units. The reorder level must be at least the safety stock.</p>
  </>;
}

function Movement({ row }: { row: Stock }) {
  const [kind, choose] = useState<keyof typeof movements>("receipt");
  const [quantity, change] = useState("");
  const adjustment = kind === "adjustment";
  const count = Number(quantity);
  const hand = row.on_hand + (kind === "withdrawal" ? -count : kind === "receipt" || adjustment ? count : 0);
  const reserved = row.reserved + (kind === "reservation" ? count : kind === "release" ? -count : 0);
  const invalid = reserved < 0 || reserved > hand || hand > limit;
  return <>
    <label>Movement type<select name="kind" value={kind}
      onChange={e => { choose(e.target.value as keyof typeof movements); change(""); }}>
      {Object.entries(movements).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
    </select></label>
    <label>{adjustment ? "Signed change in units" : "Quantity"}
      <input type="number" name="quantity" min={adjustment ? -limit : 1} max={limit}
        value={quantity} onChange={e => change(e.target.value)} required/>
    </label>
    <p className="inv-hint">{{
      receipt: "Add units received at this warehouse.", withdrawal: "Remove unreserved units from stock.",
      adjustment: "Use a negative number to reduce stock or a positive number to increase it.",
      reservation: "Set aside available units without changing stock on hand.",
      release: "Return reserved units to available stock.",
    }[kind]}</p>
    <label>{adjustment ? "Reason for adjustment" : "Note (optional)"}
      <input name="note" maxLength={300} required={adjustment}/></label>
    <div className="inv-preview" aria-live="polite">
      <h3>Balance preview · {row.unit_of_measure}</h3>
      {[["On hand", row.on_hand, hand], ["Reserved", row.reserved, reserved],
        ["Available", row.available, hand-reserved]].map(([label, from, to]) =>
        <div key={label}><span>{label}</span><strong>{amount(from)} → {amount(to)}</strong></div>)}
    </div>
    {invalid && <p className="cat-error" role="alert">Check the quantity. Stock must cover reservations and both balances must stay within range.</p>}
  </>;
}

type Props = {
  panel: Panel; canManage: boolean; open: (panel: Panel) => void; close: () => void;
  refresh: () => void; saved: (message: string) => void;
};

export function InventoryDialog({ panel, canManage, open, close, saved, refresh }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, waiting] = useState(false);
  const [error, showError] = useState("");
  const { mode } = panel;
  const row = panel.mode === "add" ? undefined : panel.row;
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !canManage) return;
    const fields = new FormData(event.currentTarget);
    const payload: Payload = row ? { expected_version: row.version } : {};
    const numbers = ["product_id", "quantity", "on_hand", "reserved", "safety_stock", "reorder_level"];
    for (const [key, field] of fields) {
      const value = String(field).trim();
      payload[key] = !value ? null : numbers.includes(key) ? Number(value) : value;
    }
    if (mode === "restore") payload.is_active = true;
    const path = row ? "inventory/" + row.id : "inventory";
    waiting(true);
    showError("");
    try {
      if (mode === "archive" && row) {
        await catalogRequest(path + "?expected_version=" + row.version, "DELETE");
        saved(row.sku + " archived. Its transaction history is retained.");
      } else {
        const result = await catalogRequest<Stock>(path + (mode === "move" ? "/transactions" : ""),
          mode === "add" || mode === "move" ? "POST" : "PATCH", payload);
        saved(result.sku + " · " + result.warehouse_code + " updated. Available stock is " + amount(result.available) + " " + result.unit_of_measure + ".");
      }
    } catch (issue) {
      waiting(false);
      showError(issue instanceof Error ? issue.message : "Unable to update inventory.");
    }
  }

  return <dialog className="catalog-dialog inv-dialog" ref={dialog} aria-labelledby="inv-title"
    onCancel={e => { e.preventDefault(); if (!busy) close(); }}>
    <header className="cat-dialog-heading">
      <h2 id="inv-title">{titles[mode]}</h2>
      <button aria-label="Close" disabled={busy} onClick={close}><X size={20}/></button>
    </header>
    {row && <div className="cat-summary">
      <div><strong>{row.product_name}</strong>
        <div className="cat-sub">{row.warehouse_code} {row.is_synthetic && <span className="cat-synthetic">Synthetic</span>}</div>
      </div>
      <Risk row={row}/>
    </div>}
    {mode === "details" && row ? <>
      <div className="cat-body"><Details row={row}/></div>
      {canManage && <footer>
        {row.is_active ? <>
          <button className="cat-danger-link" onClick={() => open({ mode: "archive", row })}><Archive size={16}/>Archive</button>
          <button className="cat-secondary" onClick={() => open({ mode: "plan", row })}><Pencil size={15}/>Edit planning</button>
          <button className="cat-primary" onClick={() => open({ mode: "move", row })}><ArrowLeftRight size={16}/>Record movement</button>
        </> : <button className="cat-primary" onClick={() => open({ mode: "restore", row })}><RotateCcw size={16}/>Restore</button>}
      </footer>}
    </> : <form onSubmit={submit}>
      <div className="cat-body">
        {mode === "archive" && <p>Only empty stock records can be archived. History stays available. You can restore this record from the Archived filter.</p>}
        {mode === "restore" && <p>Restore this warehouse record to active stock levels with its planning settings and previous history.</p>}
        {mode === "move" && row && <Movement row={row}/>}
        {(mode === "plan" || mode === "add") && <Planning row={row}/>}
      </div>
      {error && <div className="cat-error" role="alert">{error}
        {row && <button type="button" onClick={refresh}>Close and refresh</button>}
      </div>}
      <footer>
        <button type="button" className="cat-secondary" onClick={close} disabled={busy}>Cancel</button>
        <button type="submit" className={mode === "archive" ? "cat-danger" : "cat-primary"} disabled={busy}>
          {busy ? "Saving…" : mode === "plan" ? "Save changes" : titles[mode]}
        </button>
      </footer>
    </form>}
  </dialog>;
}
