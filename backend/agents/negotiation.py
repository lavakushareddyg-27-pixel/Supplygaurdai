"""Ground commercial terms in catalog evidence and keep Groq guidance internal."""
from decimal import Decimal
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from backend.llm import groq
from backend.rag.retrieval import context


class State(TypedDict, total=False):
    evidence: dict
    terms: dict
    strategy: str
    provider: str
    message: str


def benchmark(state: State):
    evidence = state["evidence"]
    offer = evidence["offer"]
    units = evidence["units"]
    competitors = evidence["competitors"]
    lowest = min((Decimal(q["price"]) for q in competitors), default=None)
    earliest = min((q["arrival"] for q in competitors), default=None)
    price = Decimal(offer["price"])
    target = min(price, lowest) if lowest is not None else price
    expedite = evidence["request"]["objective"] == "fastest" and earliest and earliest < offer["arrival"]
    # Avoid combining a competitor's faster lead time with another supplier's lower price.
    if expedite:
        target = price
    return {"terms": {
        "target": format(target, ".4f") if target < price else None,
        "quoted_total": format(price * units, ".4f"),
        "difference": format((price - target) * units, ".4f"),
        "arrival": earliest if expedite else offer["arrival"],
        "ask": "expedite" if expedite else "match" if target < price else "best_terms",
    }}


def compose(state: State):
    evidence, terms = state["evidence"], state["terms"]
    offer, request = evidence["offer"], evidence["request"]
    currency = request["currency"]
    ask = {
        "expedite": f"Could you deliver by {terms['arrival']} while holding the quoted unit price?",
        "match": f"Could you offer {currency} {terms['target']} per unit with delivery by {terms['arrival']}?",
        "best_terms": f"Could you confirm your best unit price and delivery by {terms['arrival']}?",
    }[terms["ask"]]
    message = (
        f"Hello {offer['supplier']},\n\n"
        f"Thank you for quotation {offer['quote']} for {evidence['product']} ({evidence['sku']}). "
        f"We are reviewing a quantity of {evidence['units']} {evidence['unit']} "
        f"at the quoted price of {currency} {offer['price']} per unit.\n\n"
        f"{ask} Please confirm availability and the validity period of any revised offer.\n\n"
        "Thank you,\nProcurement team"
    )
    return {"message": message}


def run(evidence, settings):
    def advise(state: State):
        terms = state["terms"]
        facts = {
            "request": terms["ask"],
            "quantity": evidence["units"],
            "lead_days": evidence["offer"]["days"],
            "deadline_specified": bool(evidence["request"]["deadline"]),
            "comparable_suppliers": len({q["supplier_id"] for q in evidence["competitors"]}),
            "synthetic": evidence["synthetic"],
            **context(evidence.get("sources", [])),
        }
        guidance = groq.complete(settings, (
            "Advise a procurement manager on how to negotiate this request. "
            "Give one concise tactical suggestion consistent with the selected request. "
            "Match means request a lower price, expedite means request earlier delivery, "
            "best_terms means request the best available terms. Do not invent concessions, "
            "commitments, other bids, facts or savings. Avoid numbers and links."
        ), facts)
        fallback = {
            "match": "Request a price match and confirm the delivery commitment before revising the order.",
            "expedite": "Ask for an earlier dispatch while protecting the current unit price.",
            "best_terms": "Ask for the best available terms and written confirmation of supply.",
        }
        return {"strategy": guidance or fallback[terms["ask"]],
                "provider": "Groq" if guidance else "Local fallback"}

    graph = StateGraph(State)
    graph.add_node("benchmark", benchmark)
    graph.add_node("advise", advise)
    graph.add_node("compose", compose)
    graph.add_edge(START, "benchmark")
    graph.add_edge("benchmark", "advise")
    graph.add_edge("advise", "compose")
    graph.add_edge("compose", END)
    outcome = graph.compile().invoke({"evidence": evidence})
    return {key: outcome[key] for key in ("terms", "strategy", "provider", "message")}
