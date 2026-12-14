"use client";

import Link from "next/link";
import { useState } from "react";
import { Automation } from "@/components/automation";
import { Activity, ArrowUpRight, Bot, Check, ChevronRight, RefreshCw, ScanSearch, ShieldCheck } from "lucide-react";
import { useCatalog } from "@/components/catalog/use-catalog";
import { catalogRequest } from "@/lib/catalog";
import "./disruptions.css";
import { Sources, type Source } from "@/components/documents/sources";

type Evidence = {
  sources?: Source[];
  title: string; location: string; priority: string; kind: string; synthetic: boolean;
  source: "orders" | "inventory"; evidence: string[]; gaps: string[];
};
type Review = {
  id: number; fingerprint: string; evidence: Evidence; decision: "pending" | "approved" | "rejected";
  actor_id: number; reviewer_id: number | null; created_at: string; reviewed_at: string | null;
  analysis: { steps: { agent: string; result: string; provider: string }[] };
};
type Signal = Evidence & { fingerprint: string; review: Review | null };
type Run = { current: boolean; review: Review };

function timestamp(value: string) {
  return new Date(/Z|[+-]\d\d:\d\d$/.test(value) ? value : value + "Z").toLocaleString();
}

export function Disruptions({ activity, canManage }: { activity: boolean; canManage: boolean }) {
  const signals = useCatalog<Signal[]>(activity ? null : "disruptions");
  const history = useCatalog<Run[]>(activity ? "disruptions/activity" : null);
  const { reload, error } = activity ? history : signals;
  const [focus, select] = useState("");
  const [busy, setBusy] = useState("");
  const [issue, setIssue] = useState("");
  const rows = activity ? history.data?.map(({ current, review }) => ({
    ...review.evidence, current, review, fingerprint: review.fingerprint,
  })) : signals.data?.map(item => ({ ...item, current: true }));
  const item = rows?.find(row => row.fingerprint === focus) ?? rows?.[0];
  const review = item?.review;

  async function submit(action: "analyze" | "approved" | "rejected") {
    if (!item || busy) return;
    setBusy(action);
    setIssue("");
    try {
      if (action === "analyze") {
        await catalogRequest("disruptions/analyze", "POST", { fingerprint: item.fingerprint });
      } else {
        await catalogRequest(`disruptions/${review!.id}/decision`, "POST", { decision: action });
      }
      select(item.fingerprint);
      reload();
    } catch (err) {
      setIssue(err instanceof Error ? err.message : "Request failed. Refresh and retry.");
    } finally { setBusy(""); }
  }

  return <div className="disruptions">
    <header><h1>{activity ? "Agent activity" : "Disruptions"}</h1>
      <button disabled={!!busy} onClick={() => { setIssue(""); reload(); }}><RefreshCw size={15}/>Refresh</button>
    </header>
    <p>{activity ? "Latest 100 analyses with evidence and review decisions." :
      "Review delivery exceptions and replenishment needs across active orders and warehouses."}</p>
    {activity && canManage && <Automation/>}
    {error ? <p role="alert">{error}</p> : !rows ? <p role="status">Loading records…</p> :
      !item ? <div className="surface ds-empty"><ShieldCheck size={30}/>
        {activity ? "No analyses yet." : "No current delivery or stock exceptions."}
        <Link href={activity ? "/disruptions" : "/agent-activity"}>{activity ? "Review disruptions" : "View agent activity"}</Link>
      </div> : <div className="ds-grid">
        <section className="surface ds-list">
          <h2>{activity ? "Analysis history" : "Current cases"} <span>{rows.length}</span></h2>
          {rows.map(row => <button key={row.fingerprint} disabled={!!busy}
            aria-pressed={row === item} onClick={() => { select(row.fingerprint); setIssue(""); }}>
            <span><strong>{row.title}</strong><small>{row.kind}</small>
              <small>{activity && row.review ? timestamp(row.review.created_at) : row.location}</small>
              <small>{row.synthetic && "Synthetic · "}{!row.current ? "Historical" : row.review?.decision ?? "Awaiting analysis"}</small>
            </span><ChevronRight size={16}/>
          </button>)}
        </section>
        <section className="surface ds-detail">
          <div className="ds-meta"><span className={item.priority === "High" ? "urgent" : ""}>{item.priority} priority</span>
            {item.synthetic && <span>Synthetic</span>}{!item.current && <span>Historical snapshot</span>}
          </div>
          <h2>{item.kind}</h2>
          <p>{item.title} · {item.location}</p>
          <div className="ds-block">
            <h3><ScanSearch size={17}/>Source evidence</h3>
            {item.evidence.map(line => <p key={line}>{line}</p>)}
            {item.gaps.map(gap => <p className="ds-gap" key={gap}>{gap}</p>)}
            <Sources sources={item.sources}/>
            <Link href={"/" + item.source}>Open {item.source}<ArrowUpRight size={14}/></Link>
            {canManage && item.current && <div><Link href={"/procurement?case=" + item.fingerprint}>
              Find alternative suppliers<ArrowUpRight size={14}/></Link></div>}
          </div>
          {review ? <>
            <div className="ds-block">
              <h3><Activity size={17}/>Agent workflow</h3>
              <small>Run #{review.id} · User #{review.actor_id} · {timestamp(review.created_at)}</small>
              {!review.analysis.steps.length && <p>Document-based guidance requires procurement access.</p>}
              {review.analysis.steps.map(step => <article key={step.agent}>
                <strong>{step.agent}</strong><small>{step.provider}</small><p>{step.result}</p>
              </article>)}
            </div>
            <div className="ds-block">
              <h3><ShieldCheck size={17}/>Buyer decision · {review.decision}</h3>
              {review.reviewed_at && <p>User #{review.reviewer_id} · {timestamp(review.reviewed_at)}</p>}
              {item.current && review.decision === "pending" && canManage && <>
                <p>Approval records your decision only. Supplier contact and order changes require separate action.</p>
                <div className="ds-actions">
                  <button className="ds-primary" disabled={!!busy} onClick={() => submit("approved")}><Check size={16}/>Approve recommendation</button>
                  <button disabled={!!busy} onClick={() => submit("rejected")}>Reject</button>
                </div>
              </>}
            </div>
          </> : canManage ? <button className="ds-primary" disabled={!!busy} onClick={() => submit("analyze")}>
            <Bot size={18}/>{busy ? "Analyzing…" : "Run analysis"}
          </button> : <p>Waiting for a manager to run the analysis.</p>}
          {issue && <p role="alert">{issue}</p>}
          <footer><Link href={activity ? "/disruptions" : "/agent-activity"}>
            {activity ? "Current disruptions" : "View agent activity"}<ChevronRight size={14}/></Link></footer>
        </section>
      </div>}
  </div>;
}
