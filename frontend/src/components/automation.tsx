"use client";

import { useState } from "react";
import { Bell, RefreshCw, Plug } from "lucide-react";
import { useCatalog } from "@/components/catalog/use-catalog";
import { catalogRequest } from "@/lib/catalog";

type State = {
  database: string; last_jobs: Partial<Record<"intake" | "notify", string>>;
  configured: boolean; model: string; jobs_enabled: boolean;
  notifications: { id: number; reviewer: number; title: string; kind: string; current: boolean;
    synthetic: boolean; notified_at: string }[];
};
const messages: Record<string, string> = {
  connected: "Groq returned a valid completion.",
  missing_key: "No key configured. Set GROQ_API_KEY in the project .env for local use.",
  invalid_key: "Groq rejected the key. Replace GROQ_API_KEY.",
  rate_limited: "Groq rate limit reached. Wait before retrying.",
  access_denied: "Groq denied access. Check project permissions.",
  model_or_request: "Check GROQ_MODEL and model access, then restart the backend.",
  timeout: "Groq timed out. Retry when the connection improves.",
  incomplete: "Groq returned an incomplete response. Retry the check.",
  unavailable: "Could not reach Groq. Check the network and provider status.",
};
const button = "inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50";

export function Automation() {
  const { data, error, reload } = useCatalog<State>("automation");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  async function run(action: "probe" | "sync") {
    setBusy(action);
    setMessage("");
    try {
      if (action === "probe") {
        const result = await catalogRequest<{status: string}>("automation/probe", "POST");
        setMessage(messages[result.status] ?? messages.unavailable);
      } else {
        const result = await catalogRequest<{current:number; captured:number; notified:number}>("automation/sync", "POST");
        setMessage(`${result.current} current signal${result.current === 1 ? "" : "s"} · ${result.captured} newly recorded · ${result.notified} new notification${result.notified === 1 ? "" : "s"}`);
      }
      reload();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Request failed. Please retry.");
    } finally { setBusy(""); }
  }
  return <section className="surface my-5 p-5 text-sm">
    <div className="flex items-center justify-between gap-2">
      <h2 className="flex items-center gap-2 text-lg font-semibold"><Bell size={18}/>Workflow notifications</h2>
      <button className={button} onClick={() => { setMessage(""); reload(); }} disabled={!!busy} aria-label="Refresh notifications"><RefreshCw size={16}/></button>
    </div>
    {error ? <p role="alert">{error}</p> : !data ? <p>Checking integrations…</p> : <>
      <p className="my-2 text-slate-600">Sync records current signals and posts approved reviews here once. No supplier contact or order changes.</p>
      <div className="my-4 flex flex-wrap items-center gap-3">
        <button className={button} onClick={() => run("sync")} disabled={!!busy}>{busy === "sync" ? "Syncing…" : "Sync signals"}</button>
        <span>n8n access {data.jobs_enabled ? "enabled" : "disabled"}</span>
        <button className={button} onClick={() => run("probe")} disabled={!!busy}><Plug size={16}/>{busy === "probe" ? "Checking…" : "Test Groq"}</button>
        <span className="break-all">{data.configured ? "Key configured" : "Local fallback"} · {data.model}</span>
      </div>
      <div className="mb-4 flex flex-wrap gap-x-5 gap-y-2 rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
        <strong>{data.database === "postgresql" ? "PostgreSQL" : "SQLite"}</strong>
        {data.jobs_enabled && (["intake", "notify"] as const).map(job =>
          <span key={job}>{job === "intake" ? "Intake" : "Notification job"} · {data.last_jobs[job]
            ? "Last success " + new Date(data.last_jobs[job]).toLocaleString()
            : "No run since API startup"}</span>)}
      </div>
      <details>
        <summary className="cursor-pointer font-medium text-blue-700">Recent notifications ({data.notifications.length})</summary>
        {!data.notifications.length && <p className="mt-2">No approved reviews have been posted.</p>}
        {data.notifications.map(n => <p key={n.id} className="mt-2 border-t border-slate-200 pt-2">
          <strong>{n.synthetic && "Synthetic · "}{n.title}</strong> · {n.kind} · {n.current ? "Current" : "Historical"}<br/>
          Review #{n.id} approved by user #{n.reviewer} · Posted {n.notified_at.replace("T"," ").slice(0,19)} UTC
        </p>)}
      </details>
    </>}
    {message && <p role="status" className="mt-3 rounded-lg bg-slate-100 p-3">{message}</p>}
  </section>;
}
