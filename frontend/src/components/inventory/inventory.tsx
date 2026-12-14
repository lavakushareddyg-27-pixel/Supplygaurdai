"use client";

import { useState } from "react";
import {
  ArrowLeftRight, Boxes, CheckCircle2, CircleAlert, Eye, History, PackageOpen, Plus, RotateCw,
  Search, TriangleAlert, Warehouse, X,
} from "lucide-react";
import { useCatalog } from "@/components/catalog/use-catalog";
import { formatDate } from "@/lib/catalog";
import {
  amount, coverage, kinds, risks, type Entry, type Page, type Panel, type Stock, type StockPage, type Summary,
} from "@/lib/inventory";
import { Ledger, Pager, Placeholder, Risk } from "./records";
import { InventoryDialog } from "./dialog";
import "../catalog/catalog.css";
import "./inventory.css";

function Overview({ summary }: { summary: Summary }) {
  const cards = [
    { label: "Active records", value: summary.active_records, icon: Boxes, color: "blue" },
    { label: "Warehouses", value: summary.warehouses, icon: Warehouse, color: "teal" },
    { label: "Low stock", value: summary.low_stock, icon: TriangleAlert, color: "amber" },
    { label: "Out of stock", value: summary.out_of_stock, icon: CircleAlert, color: "red" },
  ];
  return <div className="inv-overview" aria-label="All active inventory">
    {cards.map(({ label, value, icon: Icon, color }) => <div key={label} className={"surface inv-card " + color}>
      <span className="inv-card-icon"><Icon size={21} /></span>
      <div><span>{label}</span><strong>{amount(value)}</strong></div>
    </div>)}
  </div>;
}

function Levels({ items, open, canManage }: { items: Stock[]; open: (panel: Panel) => void; canManage: boolean }) {
  return <div className="cat-scroll">
    <table aria-label="Stock levels">
      <thead><tr>
        {["Product", "Warehouse", "On hand", "Reserved", "Available", "Daily demand", "Coverage", "Risk", "Actions"]
          .map(label => <th key={label}>{label}</th>)}
      </tr></thead>
      <tbody>{items.map(row => {
        const view = () => open({ mode: "details", row });
        return <tr key={row.id}>
          <td><div className="cat-identity"><div>
            <button onClick={view}>{row.product_name}</button>
            <div className="cat-sub">{row.sku}{row.is_synthetic && <span className="cat-synthetic">Synthetic</span>}</div>
          </div></div></td>
          <td data-label="Warehouse">{row.warehouse_code}</td>
          <td data-label="On hand">{amount(row.on_hand)}<small>{row.unit_of_measure}</small></td>
          <td data-label="Reserved">{amount(row.reserved)}</td>
          <td data-label="Available">
            <b>{amount(row.available)}</b>
            <div className="inv-bar" title="Available share of stock on hand">
              <div style={{ width: (row.on_hand ? 100 * row.available / row.on_hand : 0) + "%" }} />
            </div>
          </td>
          <td data-label="Daily demand">{amount(row.daily_demand)}
            {row.demand_source && <small className={row.demand_source}>{row.demand_source}</small>}
          </td>
          <td data-label="Coverage">{row.is_active ? coverage(row) : "—"}
            {row.estimated_stockout && <small>Est. {formatDate(row.estimated_stockout)}</small>}
          </td>
          <td data-label="Risk"><Risk row={row}/></td>
          <td className="cat-actions"><div>
            <button title="Details and history" aria-label={"View " + row.sku + " at " + row.warehouse_code} onClick={view}><Eye size={17}/></button>
            {canManage && row.is_active && <button title="Record movement" aria-label={"Move " + row.sku + " at " + row.warehouse_code}
              onClick={() => open({ mode: "move", row })}><ArrowLeftRight size={17}/></button>}
          </div></td>
        </tr>;
      })}</tbody>
    </table>
  </div>;
}

export function Inventory({ canManage }: { canManage: boolean }) {
  const [panel, open] = useState<Panel>();
  const [message, notify] = useState("");
  const [history, showHistory] = useState(false);
  const [q, search] = useState("");
  const [filter, setFilter] = useState("");
  const [page, go] = useState(1);
  const [size, resize] = useState(10);
  const params = new URLSearchParams({ q, page: String(page), page_size: String(size) });
  if (filter) params.set(history ? "kind" : filter === "archived" ? "status" : "risk", filter);
  const path = (history ? "inventory/transactions?" : "inventory?") + params;
  const { data, error, reload } = useCatalog<StockPage | Page<Entry>>(path);
  const summary = data && "summary" in data ? data.summary : null;

  function reset() {
    go(1);
    search("");
    setFilter("");
  }
  function switchTab(ledger: boolean) {
    reset();
    notify("");
    showHistory(ledger);
  }
  return (
    <div className="catalog inv">
      <div className="catalog-header">
        <h1>Inventory</h1>
        {canManage ? <button className="cat-primary" onClick={() => open({ mode: "add" })}><Plus size={17}/> Add stock record</button> :
          <span className="read-only"><Eye size={16}/> Read only</span>}
      </div>
      <nav className="catalog-tabs" aria-label="Inventory views">
        <button aria-current={!history ? "page" : undefined} onClick={() => switchTab(false)}><Boxes size={17}/> Stock levels</button>
        <button aria-current={history ? "page" : undefined} onClick={() => switchTab(true)}><History size={17}/> Transaction history</button>
      </nav>
      {message && <div className="cat-notice" role="status"><CheckCircle2 size={17}/>{message}
        <button aria-label="Dismiss" onClick={() => notify("")}><X size={16}/></button></div>}
      {!history && <div className="inv-overview-area">
        {summary && <>
          <Overview summary={summary}/>
          <div className="inv-caption">
            <span>All active records · Low stock includes stockouts</span>
            {summary.unassessed > 0 && <span>{summary.unassessed} without thresholds</span>}
            {summary.synthetic_records > 0 && <span className="cat-synthetic">{summary.synthetic_records} synthetic {summary.synthetic_records === 1 ? "record" : "records"}</span>}
          </div>
        </>}
      </div>}
      <section className="surface catalog-list">
        <div className="cat-toolbar">
          <label className="cat-search"><Search size={17}/>
            <input type="search" aria-label="Search inventory" placeholder="Search product, SKU or warehouse"
              value={q} maxLength={160} onChange={e => { search(e.target.value); go(1); }}/>
          </label>
          <select aria-label={history ? "Movement type" : "Stock status"} value={filter}
            onChange={e => { setFilter(e.target.value); go(1); }}>
            <option value="">{history ? "All transactions" : "All active records"}</option>
            {!history && <option value="alert">All low stock</option>}
            {Object.entries(history ? kinds : risks).map(([key,label]) => <option key={key} value={key}>{label}</option>)}
          </select>
          <button className="inv-refresh" onClick={reload} aria-label="Refresh inventory" title="Refresh inventory"><RotateCw size={16}/></button>
        </div>
        {!data ? <Placeholder error={error} reload={reload}/> :
          !data.items.length ? <div className="cat-placeholder"><PackageOpen size={24}/>
            {q || filter ? <>No matching records<button onClick={reset}>Clear filters</button></> :
              history ? "No transactions yet." : "No active stock records."}
          </div> :
          <>
            {"summary" in data ? <Levels items={data.items} open={open} canManage={canManage}/> : <Ledger entries={data.items}/>}
            <Pager data={data} go={go} resize={n => { resize(n); go(1); }}/>
          </>}
      </section>
      {panel && <InventoryDialog key={panel.mode} panel={panel} canManage={canManage} open={open}
        close={() => open(undefined)} refresh={() => { open(undefined); reload(); }}
        saved={notice => {
          open(undefined);
          if (["add", "archive", "restore"].includes(panel.mode)) switchTab(false);
          else go(1);
          notify(notice);
          reload();
        }}/>}
    </div>
  );
}
