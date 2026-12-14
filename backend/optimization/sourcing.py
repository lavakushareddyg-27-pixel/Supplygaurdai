"""Single-product, exact-quantity sourcing with one price tier per supplier."""
from decimal import Decimal


class SearchLimit(Exception):
    """Avoid presenting a partial search as an optimum."""


def allocate(offers, quantity, objective):
    # Relax minimums first. The cheapest tier per supplier has the same capacity
    # as its other tiers, so filling in price order gives a lower bound.
    ordered = sorted(offers, key=lambda q: (Decimal(q["price"]), q["days"], q["quote_id"]))
    budget = 20000

    def cheapest(max_days):
        nonlocal budget
        best = None
        pending = [(set(), {})]
        while pending:
            budget -= 1
            if budget < 0:
                raise SearchLimit
            excluded, fixed = pending.pop()
            choices = {}
            for offer in ordered:
                supplier = offer["supplier_id"]
                if offer["days"] > max_days or offer["quote_id"] in excluded:
                    continue
                if supplier not in fixed or fixed[supplier] == offer["quote_id"]:
                    choices.setdefault(supplier, offer)
            remaining = quantity - sum(choices[s]["minimum"] for s in fixed)
            if remaining < 0:
                continue
            cost = Decimal(0)
            lines = []
            violation = None
            for supplier, offer in choices.items():
                base = offer["minimum"] if supplier in fixed else 0
                extra = min(remaining, offer["capacity"] - base)
                remaining -= extra
                units = base + extra
                if not units:
                    continue
                if units < offer["minimum"]:
                    violation = offer
                subtotal = units * Decimal(offer["price"])
                cost += subtotal
                lines.append(dict(**offer, units=units, subtotal=format(subtotal, ".4f")))
            if remaining or (best and cost >= best[0]):
                continue
            if violation is None:
                best = cost, lines
                continue
            # Every feasible plan either omits this tier or takes at least its minimum.
            supplier = violation["supplier_id"]
            quote = violation["quote_id"]
            pending.append((excluded | {quote}, fixed))
            pending.append((excluded, {**fixed, supplier: quote}))
        return best

    if not ordered:
        return None
    deadlines = sorted({offer["days"] for offer in ordered})
    result = cheapest(deadlines[-1])
    if result and objective == "fastest":
        # Feasibility is monotonic in the latest permitted delivery date.
        lo, hi = 0, len(deadlines) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            candidate = cheapest(deadlines[mid])
            if candidate:
                result = candidate
                hi = mid
            else:
                lo = mid + 1
    if result:
        total, lines = result
        return dict(total=format(total, ".4f"), arrival=max(line["arrival"] for line in lines), lines=lines)
    return None
