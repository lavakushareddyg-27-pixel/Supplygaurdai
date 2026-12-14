"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { Check, Copy, Handshake, RefreshCw } from "lucide-react";
import { useCatalog } from "@/components/catalog/use-catalog";
import { catalogRequest } from "@/lib/catalog";
import { money } from "@/lib/orders";
import type { Offer } from "./procurement";
import { Sources, type Source } from "@/components/documents/sources";
import "./negotiations.css";

type Summary = {
  id: number; supplier: string; product: string; synthetic: boolean;
  decision: "pending" | "approved" | "rejected"; created_at: string;
};
type Detail = {
  current: boolean;
  record: {
    id: number; decision: Summary["decision"]; reviewer_id: number | null; actor_id: number;
    reviewed_at: string | null;
    evidence: {
      sources?: Source[];
      product: string; synthetic: boolean; sku: string; units: number; unit: string; as_of: string;
      request: { currency: string; quantity: number; deadline: string | null };
      offer: Offer; competitors: Offer[];
    };
    proposal: {
      strategy: string; provider: string; message: string;
      terms: { target: string | null; quoted_total: string; difference: string; arrival: string; ask: string };
    };
  };
};

export function Negotiations() {
  const id = Number(useSearchParams().get("id"));
  const history = useCatalog<Summary[]>("negotiations");
  const selected = Number.isSafeInteger(id) && id > 0 ? id : history.data?.[0]?.id;
  const detail = useCatalog<Detail>(selected ? "negotiations/" + selected : null);
  function refresh() {
    history.reload();
    detail.reload();
  }

  return <div className="neg">
    <header><h1>Negotiations</h1><button onClick={refresh}><RefreshCw size={15}/>Refresh</button></header>
    <p>Review supplier requests and supporting quotes before sharing a proposal.</p>
    <Link href="/procurement">Compare suppliers</Link>
    {history.error ? <p role="alert">{history.error}</p> : !history.data ? <p role="status">Loading proposals…</p> :
      !history.data.length ? <section className="surface neg-empty">
        <Handshake size={32}/><h2>No proposals yet</h2>
        <p>Open Procurement, compare current quotes and choose Negotiate beside an eligible offer.</p>
        <Link href="/procurement">Open procurement</Link>
      </section> :
      <div className="neg-layout">
        <nav className="surface" aria-label="Recent proposals">
          <h2>Recent proposals</h2>
          {history.data.map(row => <Link key={row.id} aria-current={row.id === selected ? "page" : undefined}
            href={"/negotiations?id=" + row.id}>
            <strong>{row.supplier}</strong><span>{row.product}</span>
            <small>#{row.id} · {row.created_at.slice(0,10)} · {row.decision}</small>
          </Link>)}
        </nav>
        {detail.error ? <p role="alert">{detail.error}</p> : !detail.data ? <p role="status">Loading proposal…</p> :
          <Proposal key={selected} detail={detail.data} refresh={refresh}/>}
      </div>}
  </div>;
}

function Proposal({ detail, refresh }: { detail: Detail; refresh: () => void }) {
  const { evidence, proposal, id, decision, reviewer_id, reviewed_at, actor_id } = detail.record;
  const { offer, request, competitors, units } = evidence;
  const { terms } = proposal;
  const price = (value: string) => money(request.currency, value);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  async function act(action: "approved" | "rejected" | "copy") {
    setBusy(true);
    setError("");
    try {
      if (action === "copy") {
        const latest = await catalogRequest<Detail>("negotiations/" + id);
        if (!latest.current || latest.record.decision !== "approved") {
          throw new Error("Proposal changed. Refresh before copying.");
        }
        await navigator.clipboard.writeText(latest.record.proposal.message);
        setCopied(true);
      } else {
        await catalogRequest("negotiations/" + id + "/decision", "POST", {decision: action});
        refresh();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Please refresh and try again.");
    } finally { setBusy(false); }
  }

  return <section className="surface neg-detail">
    <div className="neg-tags"><span>{decision}</span>{evidence.synthetic && <span>Synthetic</span>}</div>
    <h2>{offer.supplier}</h2>
    <p>{evidence.product} · {evidence.sku} · Quote {offer.quote}</p>
    {!detail.current && <p role="alert">Historical terms. Compare suppliers again for a current proposal.</p>}
    <dl>
      <div><dt>Negotiating</dt><dd>{units} of {request.quantity} {evidence.unit}</dd></div>
      <div><dt>Quoted unit price</dt><dd>{price(offer.price)}</dd></div>
      <div><dt>Quoted total</dt><dd>{price(terms.quoted_total)}</dd></div>
      <div><dt>Requested deadline</dt><dd>{request.deadline ?? "Flexible"}</dd></div>
      <div><dt>Quoted arrival</dt><dd>{offer.arrival}</dd></div>
      <div><dt>Quote expires</dt><dd>{offer.expires ?? "Open expiry"}</dd></div>
    </dl>
    <div className="neg-advice">
      <h3>{terms.target ? "Request " + price(terms.target) + " per unit" :
        terms.ask === "expedite" ? "Request delivery by " + terms.arrival : "Request best terms"}</h3>
      {terms.target && <p>Potential reduction if accepted · {price(terms.difference)}</p>}
      <p>{proposal.strategy}</p><small>Buyer guidance · {proposal.provider}</small>
    </div>
    <Sources sources={evidence.sources}/>
    <h3>Comparable offers</h3>
    {competitors.length ? competitors.map(q => <p key={q.quote_id}>
      {q.supplier} · {q.quote} · {price(q.price)} per unit · Arrival {q.arrival}
    </p>) : <p>No other supplier meets the quantity and delivery requirements.</p>}
    <h3>Supplier draft</h3>
    <div className="neg-message">{proposal.message}</div>
    <small>Proposal #{id} · Prepared by user #{actor_id} on {evidence.as_of}
      {reviewed_at && " · Reviewed by user #" + reviewer_id + " on " + reviewed_at.slice(0,10)}</small>
    {decision === "pending" && detail.current && <>
      <p>Approval enables copying. Sending the draft is a separate step.</p>
      <div className="neg-actions">
        <button disabled={busy} className="primary" onClick={() => act("approved")}><Check size={16}/>Approve draft</button>
        <button disabled={busy} onClick={() => act("rejected")}>Reject</button>
      </div>
    </>}
    {decision === "approved" && detail.current && <button disabled={busy} className="primary" onClick={() => act("copy")}>
      <Copy size={16}/>{copied ? "Copied" : "Copy supplier draft"}
    </button>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
