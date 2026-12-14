"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { ArrowRight, ClipboardList, Scale } from "lucide-react";
import { useCatalog } from "@/components/catalog/use-catalog";
import { catalogRequest } from "@/lib/catalog";
import { money } from "@/lib/orders";
import "./procurement.css";

type Options = {
  products: { id: number; name: string; synthetic: boolean; sku: string; unit: string }[];
  suppliers: { id: number; name: string; synthetic: boolean }[];
  context: { title?: string; supplier_id?: number; quantities?: Record<number, number>; currency?: string; warehouse?: string };
  today: string;
};
export type Offer = {
  supplier: string; quote: string; quote_id: number; price: string; minimum: number; capacity: number;
  days: number; arrival: string; expires: string | null;
};
type Result = {
  signature: string; offer_signature: string; as_of: string; eligible: Offer[];
  rejected: { supplier: string; quote: string | null; reasons: string[] }[];
  plan: null | { total: string; arrival: string; lines: (Offer & { units: number; subtotal: string })[] };
};

export function Procurement() {
  const source = useSearchParams().get("case");
  const { data, error, reload } = useCatalog<Options>("procurement" + (source ? "?case=" + encodeURIComponent(source) : ""));
  return <div className="sourcing">
    <h1>Procurement</h1>
    <p>Compare supplier quotes and plan replenishment for one product at a time.</p>
    {source && <Link href="/procurement">Start a separate request</Link>}
    {error ? <p role="alert">{error} <button onClick={reload}>Retry</button></p> :
      !data ? <p role="status">Loading catalog…</p> :
      !data.products.length ? <p>No active products available. <Link href="/products">View products</Link></p> :
      <Planner key={source} options={data} source={source}/>}
  </div>;
}

function Planner({ options, source }: { options: Options; source: string | null }) {
  const { context } = options;
  const router = useRouter();
  const [negotiating, setNegotiating] = useState<number>();
  const [product, setProduct] = useState(options.products[0]);
  const [quantity, setQuantity] = useState(String(context.quantities?.[product.id] ?? ""));
  const [currency, setCurrency] = useState(context.currency ?? "USD");
  const [exclude, setExclude] = useState(String(context.supplier_id ?? ""));
  const [deadline, setDeadline] = useState("");
  const [objective, setObjective] = useState("cost");
  const [result, setResult] = useState<Result>();
  const [busy, setBusy] = useState(false);
  const [issue, setIssue] = useState("");
  const [created, setCreated] = useState<{order_number: string}[]>([]);
  const request = { product_id: product.id, quantity: Number(quantity), currency, deadline: deadline || null,
    case: source, objective, exclude_supplier_id: exclude ? Number(exclude) : null };

  function reset() {
    setResult(undefined);
    setCreated([]);
    setIssue("");
  }

  async function submit(event: FormEvent<HTMLFormElement>, drafts = false) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setIssue("");
    try {
      if (drafts && result?.plan) {
        setCreated(await catalogRequest("procurement/drafts", "POST", {
          request, signature: result.signature, reference: form.get("reference"), warehouse_code: form.get("warehouse"),
        }));
      } else {
        reset();
        setResult(await catalogRequest<Result>("procurement/optimize", "POST", request));
      }
    } catch (err) {
      setIssue(err instanceof Error ? err.message : "Unable to complete this request.");
    } finally { setBusy(false); }
  }

  async function negotiate(event: FormEvent<HTMLFormElement>, offer: Offer) {
    event.preventDefault();
    if (!result || busy) return;
    const units = Number(new FormData(event.currentTarget).get("units"));
    setBusy(true);
    setNegotiating(offer.quote_id);
    setIssue("");
    try {
      const proposal = await catalogRequest<{ id: number }>("negotiations", "POST", {
        request, units, quote_id: offer.quote_id, offer_signature: result.offer_signature,
      });
      router.push("/negotiations?id=" + proposal.id);
    } catch (err) {
      setIssue(err instanceof Error ? err.message : "Could not prepare the proposal.");
    } finally {
      setBusy(false);
      setNegotiating(undefined);
    }
  }

  const plan = result?.plan;
  return <div className="sourcing-grid">
    <form className="surface" onSubmit={event => submit(event)} onChange={reset}>
      <fieldset disabled={busy}>
        <h2><ClipboardList size={18}/>Purchase request</h2>
        {context.title && <p>From disruption · {context.title}</p>}
        <label>Product<select value={product.id} onChange={event => {
          const next = options.products.find(row => row.id === Number(event.target.value))!;
          setProduct(next);
          setQuantity(String(context.quantities?.[next.id] ?? ""));
        }}>{options.products.map(p => <option key={p.id} value={p.id}>{p.name} · {p.sku}</option>)}</select></label>
        {product.synthetic && <small>Synthetic catalog</small>}
        <label>Quantity ({product.unit})<input required type="number" min="1" max={context.quantities?.[product.id] ?? 2147483647}
          value={quantity} onChange={e => setQuantity(e.target.value)}/></label>
        <label>Currency<input required maxLength={3} pattern="[A-Z]{3}" value={currency}
          onChange={e => setCurrency(e.target.value.toUpperCase())}/></label>
        <label>Deliver by (optional)<input type="date" value={deadline} min={options.today} onChange={e => setDeadline(e.target.value)}/></label>
        <label>Exclude supplier<select disabled={!!context.supplier_id} value={exclude} onChange={e => setExclude(e.target.value)}>
          <option value="">Include all suppliers</option>
          {options.suppliers.map(s => <option key={s.id} value={s.id}>{s.name}{s.synthetic ? " · Synthetic" : ""}</option>)}
        </select></label>
        <label>Optimize for<select value={objective} onChange={e => setObjective(e.target.value)}>
          <option value="cost">Lowest total cost</option><option value="fastest">Earliest complete delivery</option>
        </select></label>
        <button type="submit">{busy ? "Working…" : "Compare suppliers"}<ArrowRight size={16}/></button>
      </fieldset>
    </form>
    <div aria-live="polite">
      {issue && <p role="alert">{issue}</p>}
      {!result ? <section className="surface sourcing-empty"><Scale size={32}/>
        <h2>Supplier comparison</h2><p>Enter your requirements to compare current offers and split quantities across suppliers when needed.</p></section> :
        <><section className="surface">
          <h2>{plan ? "Recommended allocation" : "No feasible allocation"}</h2>
          {plan ? <>
            <strong className="sourcing-total">{money(currency, plan.total)}</strong>
            <p>{quantity} {product.unit} · Complete by {plan.arrival} · Quoted goods only</p>
            {plan.lines.map(line => <article key={line.quote_id}><strong>{line.supplier}</strong>
              <p>{line.units} × {money(currency, line.price)} = {money(currency, line.subtotal)}</p>
              <p>{line.quote} · {line.days} days · Expected {line.arrival}</p></article>)}
            {created.length ? <p role="status">Drafts created · {created.map(d => d.order_number).join(", ")} · <Link href="/orders">Open orders</Link></p> :
              <form onSubmit={event => submit(event, true)}>
                <fieldset disabled={busy}>
                  <p>Review before creating one draft per supplier. Existing orders stay open.</p>
                  <label>Order reference<input name="reference" maxLength={40} pattern="[a-zA-Z0-9_\-]+" required placeholder="Letters, digits, hyphens or underscores"/></label>
                  <label>Receiving warehouse<input name="warehouse" maxLength={40} required defaultValue={context.warehouse ?? ""}/></label>
                  <button type="submit">Create draft orders</button>
                </fieldset>
              </form>}
          </> : <p>{result.eligible.length ? "Available capacity and minimum quantities cannot cover this exact request." :
            "No eligible quotations. Review supplier mappings and quote terms."} <Link href="/suppliers">View suppliers</Link></p>}
        </section>
        <section className="surface"><h2>Quote comparison · {result.as_of}</h2>
          {!result.eligible.length && !result.rejected.length && <p>No supplier mappings for this product.</p>}
          {result.eligible.map(o => <article key={o.quote_id}><strong>{o.supplier} · {o.quote}</strong>
            <p>{money(currency,o.price)} per unit · Minimum {o.minimum} · Capacity {o.capacity}</p>
            <p>{o.days} days · Arrival {o.arrival} · {o.expires ? "Expires " + o.expires : "Open expiry"}</p>
            <form className="quote-action" onSubmit={event => negotiate(event, o)}>
              <label>Negotiation quantity<input name="units" required type="number" disabled={busy}
                min={o.minimum} max={Math.min(Number(quantity), o.capacity)}
                defaultValue={plan?.lines.find(line => line.quote_id === o.quote_id)?.units ?? Math.min(Number(quantity), o.capacity)}/></label>
              <button disabled={busy} aria-label={"Negotiate with " + o.supplier}>
                {negotiating === o.quote_id ? "Drafting…" : "Negotiate"}
              </button>
            </form>
          </article>)}
          {result.rejected.length > 0 && <h3>Excluded offers</h3>}
          {result.rejected.map((o,i) => <article key={i}><strong>{o.supplier} {o.quote}</strong><p>{o.reasons.join(" · ")}</p></article>)}
        </section></>}
    </div>
  </div>;
}
