"""Read the verified SCMS snapshot and emit a descriptive JSON profile."""
from collections import Counter
import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path

from backend.ml.download_data import ROOT, metadata, verify


DATE_FORMATS = ("%d-%b-%y", "%m/%d/%y", "%m/%d/%Y", "%d-%b-%Y")
DATE_MARKERS = {"Pre-PQ Process", "Date Not Captured", "N/A - From RDC"}
INTEGER_FIELDS = {"ID", "Unit of Measure (Per Pack)", "Line Item Quantity"}
DECIMAL_FIELDS = {"Line Item Value", "Pack Price", "Unit Price", "Line Item Insurance (USD)"}
MIXED_FIELDS = {"Weight (Kilograms)", "Freight Cost (USD)"}
IDENTIFIERS = {"Project Code", "PQ #", "PO / SO #", "ASN/DN #"}


def parse_date(value):
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def number(value):
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        return None
    return parsed if parsed.is_finite() else None


def field_profile(name, values):
    observations = [value for value in values if value.strip()]
    kinds = {
        "integer": INTEGER_FIELDS,
        "decimal": DECIMAL_FIELDS,
        "mixed_decimal_text": MIXED_FIELDS,
        "identifier_text": IDENTIFIERS,
    }
    kind = next((key for key, fields in kinds.items() if name in fields), "text")
    result = {
        "type": "date_text" if name.endswith(" Date") else kind,
        "blank": len(values) - len(observations),
        "distinct_nonblank": len(set(observations)),
    }
    if name.endswith(" Date"):
        counts = Counter(value for value in observations if value in DATE_MARKERS)
        candidates = [value for value in observations if value not in DATE_MARKERS]
        parsed = [value for token in candidates if (value := parse_date(token)) is not None]
        result.update(date_markers=dict(counts), invalid_dates=len(candidates) - len(parsed),
                      date_min=min(parsed).isoformat() if parsed else None,
                      date_max=max(parsed).isoformat() if parsed else None)
    elif kind in ("integer", "decimal", "mixed_decimal_text"):
        numeric = [parsed for value in observations if (parsed := number(value)) is not None]
        result["numeric"] = len(numeric)
        result["nonnumeric"] = len(observations) - len(numeric)
        if kind == "integer":
            result["fractional"] = sum(value != value.to_integral_value() for value in numeric)
    elif "N/A" in observations:
        result["literal_na"] = observations.count("N/A")
    return result


def inspect_csv(path: Path, source: dict) -> dict:
    verify(path, source)
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, strict=True)
        header = next(reader, [])
        if (len(header) != source["expected_columns"] or len(set(header)) != len(header)
                or not set(source["required_fields"].values()).issubset(header)):
            raise ValueError("Unexpected SCMS header or missing required columns.")
        rows = []
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"Record ending on physical line {reader.line_num} has {len(row)} fields.")
            rows.append(row)
    if len(rows) != source["expected_rows"]:
        raise ValueError(f"Expected {source['expected_rows']} records. Found {len(rows)}.")

    fields = dict(zip(header, zip(*rows)))
    keys = source["required_fields"]
    scheduled = [parse_date(value) for value in fields[keys["scheduled_delivery"]]]
    actual = [parse_date(value) for value in fields[keys["actual_delivery"]]]
    deltas = [(a - s).days for a, s in zip(actual, scheduled) if a is not None and s is not None]
    recorded = [parse_date(value) for value in fields["Delivery Recorded Date"]]
    po_sent = [parse_date(value) for value in fields["PO Sent to Vendor Date"]]
    return {
        "rows": len(rows),
        "columns": len(header),
        "fields": {name: field_profile(name, values) for name, values in fields.items()},
        "duplicates": {
            "exact_rows": len(rows) - len({tuple(row) for row in rows}),
            "distinct_order_shipment_pairs": len(set(zip(fields[keys["order"]], fields[keys["shipment"]]))),
        },
        "delivery_comparison": {
            "paired": len(deltas), "early": sum(d < 0 for d in deltas),
            "same_day": deltas.count(0), "late": sum(d > 0 for d in deltas),
            "min_delta_days": min(deltas) if deltas else None,
            "max_delta_days": max(deltas) if deltas else None,
            "po_sent_after_scheduled": sum(p is not None and s is not None and p > s for p, s in zip(po_sent, scheduled)),
            "recorded_before_delivered": sum(r is not None and a is not None and r < a for r, a in zip(recorded, actual)),
        },
    }


def main():
    source = metadata()
    print(json.dumps(inspect_csv(ROOT / source["local_path"], source), indent=2))


if __name__ == "__main__":
    main()
