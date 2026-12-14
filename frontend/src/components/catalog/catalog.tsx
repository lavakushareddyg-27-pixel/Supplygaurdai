"use client";

import { useState } from "react";
import {
  ArrowDown, ArrowUp, ArrowUpDown, Ban, Building2, CheckCircle2, ChevronLeft, ChevronRight,
  Eye, FileText, Link2, LoaderCircle, Package, Pencil, Plus, Search, X,
} from "lucide-react";
import {
  available, catalogs, days, formatDate, price, recordName,
  type CatalogRow, type Directory, type Operation, type Resource, type Results, type Scope,
} from "@/lib/catalog";
import { useCatalog } from "./use-catalog";
import { CatalogDialog } from "./dialog";
import "./catalog.css";

const columns: Record<Resource, [string, string][]> = {
  suppliers: [["name", "Supplier"], ["contact_email", "Contact email"], ["product_count", "Products"], ["capacity", "Order capacity"]],
  products: [["name", "Product"], ["unit_of_measure", "Unit"], ["available_quantity", "Available stock"], ["supplier_count", "Suppliers"]],
  "supplier-products": [["supplier_sku", "Supplier SKU"], ["supplier_name", "Supplier"], ["product_name", "Product"],
    ["effective_capacity", "Capacity"], ["lead_time_days", "Lead time"], ["available_quantity", "Available stock"]],
  quotations: [["quote_number", "Quotation"], ["supplier_name", "Supplier"], ["product_name", "Product"],
    ["unit_price", "Unit price"], ["lead_time_days", "Lead time"], ["valid_until", "Expires"]],
};
const icons = { suppliers: Building2, products: Package, "supplier-products": Link2, quotations: FileText };

function values(resource: Resource, row: CatalogRow) {
  switch (resource) {
    case "suppliers": return [row.contact_email, row.product_count, row.capacity];
    case "products": return [row.unit_of_measure, row.available_quantity?.toLocaleString(), row.supplier_count];
    case "supplier-products": return [row.supplier_name, row.product_name, row.effective_capacity,
      days(row.lead_time_days), available(row)];
    case "quotations": return [row.supplier_name, row.product_name, price(row),
      days(row.lead_time_days), formatDate(row.valid_until)];
  }
}

type Panel = { operation: Operation; row?: CatalogRow };
type Location = { resource: Resource; scope?: Scope };

export function Catalog({ section, canManage }: { section: Directory; canManage: boolean }) {
  const [location, setLocation] = useState<Location>({ resource: section });
  const [message, setMessage] = useState("");
  const { resource, scope } = location;
  const [panel, setPanel] = useState<Panel>();
  const [revision, setRevision] = useState(0);
  function navigate(resource: Resource, scope?: Scope) {
    setLocation({ resource, scope });
    setPanel(undefined);
    setMessage("");
  }

  return (
    <div className="catalog">
      <div className="catalog-header">
        <h1>{catalogs[section].title}</h1>
        {canManage ? (
          <button className="cat-primary" onClick={() => setPanel({ operation: "add" })}>
            <Plus size={17} /> Add {catalogs[resource].singular}
          </button>
        ) : <span className="read-only"><Eye size={16} /> Read only</span>}
      </div>
      <nav aria-label="Catalog views" className="catalog-tabs">
        {([section, "supplier-products", "quotations"] as Resource[]).map((key) => {
          const Icon = icons[key];
          return (
            <button key={key} aria-current={resource === key ? "page" : undefined} onClick={() => navigate(key)}>
              <Icon size={17} />
              {key === section ? "Directory" : catalogs[key].title}
            </button>
          );
        })}
      </nav>
      {message && <div className="cat-notice" role="status">
        <CheckCircle2 size={17} /> {message}
        <button aria-label="Dismiss" onClick={() => setMessage("")}><X size={16} /></button>
      </div>}
      <DirectoryTable key={resource + (scope?.name ?? "") + revision} resource={resource} scope={scope}
        clearScope={() => navigate(resource)} canManage={canManage} open={setPanel} />
      {panel && <CatalogDialog key={panel.operation} resource={resource} operation={panel.operation}
        row={panel.row} canManage={canManage} close={() => setPanel(undefined)} browse={navigate}
        change={(operation, row) => setPanel({ operation, row })}
        saved={(notice) => {
          if (panel.operation === "add" && scope) setLocation({ resource });
          setPanel(undefined);
          setMessage(notice);
          setRevision(revision + 1);
        }} />}
    </div>
  );
}

function DirectoryTable({ resource, scope, canManage, open, clearScope }: Location & {
  canManage: boolean; open: (panel: Panel) => void; clearScope: () => void;
}) {
  const [q, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [sort, setSort] = useState(columns[resource][0][0]);
  const [direction, setDirection] = useState("asc");
  const params = new URLSearchParams({ q, status, page: String(page), page_size: String(size), sort, direction });
  if (scope) params.set(scope.field, String(scope.id));
  const { data, error, reload } = useCatalog<Results>(resource + "?" + params);
  const headings = [...columns[resource], ["status", "Status"]];
  const Icon = icons[resource];
  function orderBy(field: string) {
    setPage(1);
    setDirection(sort === field && direction === "asc" ? "desc" : "asc");
    setSort(field);
  }
  function reset() {
    setSearch("");
    setStatus("all");
    setPage(1);
    clearScope();
  }
  const labels = catalogs[resource];
  return (
    <section className="surface catalog-list" aria-label={labels.title}>
      <div className="cat-toolbar">
        <label className="cat-search">
          <Search size={17} />
          <input type="search" value={q} maxLength={160} aria-label="Search records"
            placeholder={"Search " + labels.title.toLowerCase()} onChange={event => {
              setPage(1);
              setSearch(event.target.value);
            }} />
        </label>
        <select aria-label="Filter by status" value={status} onChange={event => {
          setPage(1);
          setStatus(event.target.value);
        }}>
          <option value="all">All statuses</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
          {resource === "quotations" && <option value="expired">Expired</option>}
        </select>
        {scope && <button className="cat-scope" onClick={clearScope}>{scope.name} <X size={14} /></button>}
        <div className="cat-mobile-sort">
          <select aria-label="Sort by" value={sort} onChange={event => orderBy(event.target.value)}>
            {headings.map(([field, label]) => <option key={field} value={field}>{label}</option>)}
          </select>
          <button aria-label="Reverse order" onClick={() => orderBy(sort)}>
            {direction === "asc" ? <ArrowUp size={16} /> : <ArrowDown size={16} />}
          </button>
        </div>
      </div>
      {error ? (
        <div className="cat-placeholder" role="alert">{error}<button onClick={reload}>Try again</button></div>
      ) : !data ? (
        <div className="cat-placeholder" role="status"><LoaderCircle size={22} className="animate-spin" />Loading records…</div>
      ) : !data.items.length ? (
        <div className="cat-placeholder">
          <Icon size={24} />
          {q || status !== "all" || scope ? <>No matching records<button onClick={reset}>Clear filters</button></> :
            "No " + labels.title.toLowerCase() + " yet"}
        </div>
      ) : (
        <>
          <div className="cat-scroll">
            <table>
              <thead><tr>
                {headings.map(([field, label]) => {
                  const SortIcon = field !== sort ? ArrowUpDown : direction === "asc" ? ArrowUp : ArrowDown;
                  return (
                    <th key={field} aria-sort={field !== sort ? "none" : direction === "asc" ? "ascending" : "descending"}>
                      <button onClick={() => orderBy(field)}>{label}<SortIcon size={13} /></button>
                    </th>
                  );
                })}
                <th>Actions</th>
              </tr></thead>
              <tbody>
                {data.items.map(row => {
                  const name = recordName(row);
                  const title = resource === "supplier-products" ? row.supplier_sku : name;
                  const view = () => open({ operation: "view", row });
                  return (
                    <tr key={row.id}>
                      <td><div className="cat-identity">
                        <span className="cat-symbol"><Icon size={19} /></span>
                        <div>
                          <button onClick={view}>{title}</button>
                          <div className="cat-sub">{row.code ?? row.sku}
                            {row.is_synthetic && <span className="cat-synthetic">Synthetic</span>}
                          </div>
                        </div>
                      </div></td>
                      {values(resource, row).map((value, index) => (
                        <td key={index} data-label={headings[index + 1][1]}>
                          <span>{value ?? "Not recorded"}</span>
                        </td>
                      ))}
                      <td data-label="Status"><span className={"cat-status " + row.status}>{row.status}</span></td>
                      <td className="cat-actions">
                        <div>
                          <button title="View" aria-label={"View " + title} onClick={view}><Eye size={17} /></button>
                          {canManage && row.is_active && <>
                            <button title="Edit" aria-label={"Edit " + title} onClick={() => open({ operation:"edit", row })}><Pencil size={16} /></button>
                            <button title="Deactivate" aria-label={"Deactivate " + title} onClick={() => open({ operation:"deactivate", row })}><Ban size={16} /></button>
                          </>}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="cat-footer">
            <span>{(page - 1) * size + 1}–{Math.min(page * size, data.total)} of {data.total}</span>
            <label>Rows <select aria-label="Rows per page" value={size} onChange={event => {
              setPage(1);
              setSize(Number(event.target.value));
            }}>
              {[5,10,25,50].map(number => <option key={number}>{number}</option>)}
            </select></label>
            <button aria-label="Previous page" disabled={page === 1} onClick={() => setPage(page - 1)}><ChevronLeft size={16} /></button>
            <button aria-label="Next page" disabled={page * size >= data.total} onClick={() => setPage(page + 1)}><ChevronRight size={16} /></button>
          </div>
        </>
      )}
    </section>
  );
}
