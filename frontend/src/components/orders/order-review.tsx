import { useState } from "react";
import { catalogRequest } from "@/lib/catalog";
import type { Order } from "@/lib/orders";
import { Sources, type Source } from "@/components/documents/sources";

type Review = {
  sources: Source[];
  flags: string[];
  planned_days: number | null;
  days_until_due: number | null;
  prior_orders: number;
  supplier_median_days: number | null;
  advice: string | null;
  provider: "groq" | "unavailable" | "disabled";
};

export function OrderReview({ order }: { order: Order }) {
  const [result, setResult] = useState<Review>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function review() {
    setLoading(true);
    setError("");
    setResult(undefined);
    try {
      const path = `orders/${order.id}/review?expected_version=${order.version}`;
      setResult(await catalogRequest<Review>(path, "POST"));
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Unable to review the order.");
    } finally {
      setLoading(false);
    }
  }

  return <section className="po-review" aria-label="Delivery review">
    <div>
      <h3>Delivery review</h3>
      <button className="cat-secondary" disabled={loading} onClick={review}>
        {loading ? "Reviewing…" : result ? "Refresh review" : "Review schedule"}
      </button>
    </div>
    {error && <p role="alert">{error}</p>}
    <div aria-live="polite">
      {result && <>
        <strong>{result.flags.length ? "Needs review" : "No schedule flags"}</strong>
        <Sources sources={result.sources}/>
        {result.flags.map(flag => <p key={flag}>{flag}</p>)}
        {result.planned_days !== null && <p>Planned window · {result.planned_days} days</p>}
        <p>Supplier history · {result.prior_orders} earlier completed orders
          {result.supplier_median_days === null ? " (three required for comparison)" :
            ` · Median ${result.supplier_median_days} days`}</p>
        {result.advice ? <p><strong>Groq suggestion</strong> · {result.advice}</p> :
          <p className="po-muted">{result.provider === "disabled" ?
            "Local checks only. Groq is disabled." : "Groq unavailable. Showing local checks."}</p>}
      </>}
    </div>
  </section>;
}
