"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { Activity, ArrowUpRight, Boxes, Building2, ClipboardList, Download, Handshake, RefreshCw, Siren } from "lucide-react";
import { useCatalog } from "@/components/catalog/use-catalog";
import { PageHeading } from "@/components/page-content";

const sections = {
  inventory: ["Inventory", Boxes, "Active stock positions by risk level"],
  suppliers: ["Suppliers", Building2, "Supplier accounts by status"],
  orders: ["Orders", ClipboardList, "Non-archived purchase orders by status"],
  disruptions: ["Disruptions", Siren, "Current signals by cause"],
  negotiations: ["Negotiations", Handshake, "Drafts by internal decision"],
  "agent-activity": ["Agent activity", Activity, "Saved review steps and negotiation drafts by provider"],
} as const;
type Section = keyof typeof sections;
const keys = Object.keys(sections) as Section[];
type Panel = { total: number; synthetic: number; counts: Record<string, number> };
type Analytics = {
  panels: Record<Section, Panel>;
  schedule: Record<string, number>;
  open_values: Record<string, string>;
};
type Row = Record<string, string | number | null>;
type Report = { rows: Row[]; aggregated: boolean };
type Snapshot = (Analytics | Report) & { generated_at: string };

const control = "inline-flex items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50";
const colors = ["#2864dc", "#0d9488", "#7558ca", "#cd741c", "#64748b", "#c4445a"];

function Overview({ data, source }: { data: Analytics; source: string }) {
  const schedule = data.schedule;
  const metrics = [
    ["Open orders", Object.values(schedule).reduce((a, b) => a + b, 0)],
    ["Overdue", schedule.Overdue ?? 0],
    ["Missing due date", schedule["No due date"] ?? 0],
    ["Low or depleted", ["Low", "Critical", "Out"].reduce((n, k) => n + (data.panels.inventory.counts[k] ?? 0), 0)],
  ];
  return <>
    <section className="rounded-xl bg-[#132948] p-5 text-white sm:p-6">
      {keys.some(k => data.panels[k].synthetic > 0) && <p className="mb-4 text-xs font-semibold uppercase tracking-wider text-amber-200">
        {keys.every(k => data.panels[k].total === data.panels[k].synthetic) ? "Synthetic data only" : "Includes synthetic data"}
      </p>}
      <div className="grid grid-cols-2 gap-5 sm:grid-cols-4">
        {metrics.map(([label, value]) => <div key={label}>
          <p className="text-sm text-blue-100">{label}</p>
          <p className="mt-1 text-3xl font-semibold tabular-nums">{value}</p>
        </div>)}
      </div>
      <div className="mt-5 flex flex-wrap gap-x-5 gap-y-1 border-t border-white/20 pt-4 text-sm">
        <span className="text-blue-100">Full value of open orders</span>
        {Object.entries(data.open_values).map(([currency, amount]) =>
          <strong key={currency}>{currency} {amount.replace(/(\.\d{2})00$/, "$1")}</strong>)}
        {!Object.keys(data.open_values).length && <span>No open orders</span>}
      </div>
    </section>
    <div className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      {keys.map(key => {
        const [title, Icon, subtitle] = sections[key];
        const { total, counts, synthetic } = data.panels[key];
        const groups = Object.entries(counts).sort((a,b) => b[1] - a[1]);
        return <Link className="surface flex flex-col gap-3 p-5 transition-shadow hover:shadow-md" key={key}
          href={"/reports?section=" + key + "&source=" + source}>
          <div className="flex items-center gap-2 font-semibold"><Icon size={18} color="#245edc" />
            <h2>{title}</h2><ArrowUpRight size={17} className="ml-auto text-slate-500" />
          </div>
          <p className="text-sm text-slate-600">{subtitle}</p>
          <div className="flex items-center gap-3">
            <strong className="text-3xl font-semibold">{total}</strong>
            {synthetic > 0 && <span className="rounded bg-amber-50 px-2 py-1 text-xs font-medium text-amber-900">{synthetic} synthetic</span>}
          </div>
          {total === 0 ? <p className="text-sm text-slate-500">No matching records</p> : <>
            <div className="flex h-2 overflow-hidden rounded-full" aria-hidden="true">
              {groups.map(([name, n], i) => <span key={name} style={{ width: n/total*100+"%", background: colors[i % colors.length] }} />)}
            </div>
            {groups.map(([name, n], i) => <div key={name} className="flex items-center gap-2 text-sm">
              <span className="size-2 rounded-full" style={{background: colors[i % colors.length]}} />
              {name}<strong className="ml-auto">{n}</strong>
            </div>)}
          </>}
        </Link>;
      })}
    </div>
  </>;
}

function download(rows: Row[], columns: string[], filename: string) {
  function cell(value: Row[string]) {
    const text = String(value ?? "");
    const safe = typeof value === "string" && /^[\s\p{Cc}]*[=+@-]/u.test(text) ? "'" + text : text;
    return '"' + safe.replaceAll('"', '""') + '"';
  }
  const csv = [columns.map(cell).join(","), ...rows.map(row => columns.map(k => cell(row[k])).join(","))];
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["\uFEFF" + csv.join("\r\n")], { type: "text/csv;charset=utf-8" }));
  link.download = filename + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function Table({ report, section, source }: { report: Report; section: Section; source: string }) {
  const [query, search] = useState("");
  const [page, move] = useState(0);
  const columns = Object.keys(report.rows[0] ?? {});
  const term = query.trim().toLowerCase();
  const rows = report.rows.filter(row => Object.values(row).some(v => String(v ?? "").toLowerCase().includes(term)));
  const start = page * 15;
  return <section className="surface min-w-0 overflow-hidden">
    <div className="flex flex-wrap items-center justify-between gap-3 p-5">
      <div><h2 className="font-semibold">{sections[section][0]}</h2>
        <p className="text-sm text-slate-600">{sections[section][2]}{report.aggregated && " · Analyst summary only"}</p>
      </div>
      <input type="search" aria-label="Search report" className={control + " min-w-0 max-w-full"} placeholder="Search report"
        value={query} onChange={e => { search(e.target.value); move(0); }} />
      <button className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
        disabled={!rows.length} onClick={() => download(rows, columns, "supplyguard-" + section + "-" + source)}>
        <Download size={16}/>Download CSV ({rows.length})
      </button>
    </div>
    {!rows.length ? <p className="border-t border-slate-200 p-10 text-center text-sm text-slate-600">No matching records</p> :
      <div className="overflow-x-auto">
        <table className="w-full whitespace-nowrap text-left text-sm tabular-nums" aria-label={sections[section][0]}>
          <thead className="bg-slate-100 text-xs text-slate-600"><tr>{columns.map(c =>
            <th scope="col" className="px-4 py-3" key={c}>{c}</th>)}</tr></thead>
          <tbody>{rows.slice(start, start+15).map((r, i) => <tr className="border-b border-slate-200 hover:bg-blue-50" key={i}>
            {columns.map(c => <td className="px-4 py-3" key={c}>{r[c] ?? "—"}</td>)}
          </tr>)}</tbody>
        </table>
      </div>}
    {rows.length > 0 && <div className="flex flex-wrap items-center gap-2 p-4 text-sm">
      <span className="mr-auto">{start + 1}–{Math.min(start+15, rows.length)} of {rows.length}</span>
      <button className={control} disabled={!page} onClick={() => move(page-1)}>Previous</button>
      <button className={control} disabled={start+15 >= rows.length} onClick={() => move(page+1)}>Next</button>
    </div>}
  </section>;
}

export function Reporting({ reports }: { reports: boolean }) {
  const params = useSearchParams();
  const section = keys.find(k => k === params.get("section")) ?? "inventory";
  const source = ["synthetic", "operational"].find(s => s === params.get("source")) ?? "all";
  const path = (reports ? "reports?section=" + section + "&" : "analytics?") + "source=" + source;
  const { data, error, reload } = useCatalog<Snapshot>(path);
  function change(key: string, value: string) {
    const url = new URL(window.location.href);
    url.searchParams.set(key, value);
    window.history.pushState(null, "", url);
  }
  return <>
    <PageHeading title={reports ? "Reports" : "Analytics"} description={reports
      ? "Search a report and download all matching rows across pages."
      : "Select a card to inspect its underlying records."} />
    <div className="mb-4 flex flex-wrap items-center gap-3">
      {reports && <select aria-label="Report" className={control} value={section} onChange={e => change("section", e.target.value)}>
        {keys.map(k => <option key={k} value={k}>{sections[k][0]}</option>)}
      </select>}
      <select aria-label="Record source" className={control} value={source} onChange={e => change("source", e.target.value)}>
        <option value="all">Operational + synthetic</option>
        <option value="operational">Operational only</option>
        <option value="synthetic">Synthetic only</option>
      </select>
      <button className={control} onClick={reload}><RefreshCw size={14}/>Refresh</button>
      {data && <span className="text-xs text-slate-600">Updated {new Date(data.generated_at).toLocaleString()}</span>}
      <Link className="ml-auto text-sm font-semibold text-blue-700" href={(reports ? "/analytics" : "/reports") + "?source=" + source}>
        {reports ? "View analytics" : "View reports"} →
      </Link>
    </div>
    {error ? <p role="alert" className="surface p-6 text-red-800">{error} Select Refresh to retry.</p> :
      !data ? <p role="status" className="surface p-6">Loading records…</p> :
      "rows" in data ? <Table key={path} report={data} section={section} source={source}/> : <Overview data={data} source={source}/>}
  </>;
}
