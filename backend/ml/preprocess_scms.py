"""Clean the pinned SCMS CSV for local descriptive analysis."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from backend.ml.download_data import ROOT, metadata, verify


PROCESSED = ROOT / "data" / "processed"
CLEANED_NAME = "scms_cleaned.csv"
CANDIDATES_NAME = "scms_candidate_features.csv"
OUTCOMES_NAME = "scms_outcomes.csv"

COLUMNS = dict(zip(
    (
        "ID", "Project Code", "PQ #", "PO / SO #", "ASN/DN #", "Country", "Managed By",
        "Fulfill Via", "Vendor INCO Term", "Shipment Mode", "PQ First Sent to Client Date",
        "PO Sent to Vendor Date", "Scheduled Delivery Date", "Delivered to Client Date",
        "Delivery Recorded Date", "Product Group", "Sub Classification", "Vendor",
        "Item Description", "Molecule/Test Type", "Brand", "Dosage", "Dosage Form",
        "Unit of Measure (Per Pack)", "Line Item Quantity", "Line Item Value", "Pack Price",
        "Unit Price", "Manufacturing Site", "First Line Designation", "Weight (Kilograms)",
        "Freight Cost (USD)", "Line Item Insurance (USD)",
    ),
    (
        "source_id", "project_code", "pq_id", "order_id", "shipment_id", "country", "managed_by",
        "fulfill_via", "incoterm", "shipment_mode", "pq_sent_date", "po_sent_date",
        "scheduled_date", "delivered_date", "recorded_date", "product_group", "sub_classification",
        "vendor", "item_description", "molecule_test_type", "brand", "dosage", "dosage_form",
        "units_per_pack", "line_quantity", "line_value", "pack_price", "unit_price",
        "manufacturing_site", "first_line_designation", "weight_kg", "freight_usd", "insurance_usd",
    ),
    strict=True,
))
DATES = ("pq_sent_date", "po_sent_date", "scheduled_date", "delivered_date", "recorded_date")
DECIMALS = ("line_value", "pack_price", "unit_price", "weight_kg", "freight_usd", "insurance_usd")
DATE_MARKERS = frozenset({"pre-pq process", "date not captured", "n/a - from rdc", "n/a"})
MISSING_TEXT = frozenset({"", "n/a"})
GROUP_KEYS = ("source_id", "order_id", "shipment_id")
OUTCOMES = ("delivered_date", "recorded_date", "delay_days", "late_delivery", "extreme_delay")
# These are exploratory candidates. Even fields on this list require proof of availability at scoring time.
CANDIDATES = (
    "country", "managed_by", "fulfill_via", "incoterm", "product_group", "sub_classification",
    "molecule_test_type", "brand", "dosage", "dosage_form", "units_per_pack", "line_quantity",
    "vendor_key", "scheduled_date", "po_sent_date", "pq_sent_date",
)
EXTREME_ABS_DAYS = 30


def normalized_text(series):
    return series.str.normalize("NFKC").str.replace(r"\s+", " ", regex=True).str.strip()


def with_missing(series):
    trimmed = normalized_text(series)
    return trimmed.mask(trimmed.str.casefold().isin(MISSING_TEXT))


def parse_dates(series):
    text = normalized_text(series)
    markers = text.str.casefold().isin(DATE_MARKERS)
    blanks = text.isna() | text.eq("")
    value = text.mask(markers | blanks)
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for pattern in ("%d-%b-%y", "%m/%d/%y", "%d-%b-%Y", "%m/%d/%Y"):
        pending = value.where(parsed.isna())
        parsed = parsed.fillna(pd.to_datetime(pending, format=pattern, errors="coerce"))
    return parsed, {
        "placeholder_counts": {str(k): int(v) for k, v in text[markers].value_counts().items()},
        "blank": int(blanks.sum()),
        "invalid": int((value.notna() & parsed.isna()).sum()),
    }


def parse_numbers(series, *, positive_integer=False):
    value = with_missing(series)
    numeric_format = value.str.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", na=False)
    number = pd.to_numeric(value.where(numeric_format), errors="coerce")
    finite = np.isfinite(number).fillna(False)
    allowed = finite & number.ge(0)
    if positive_integer:
        allowed = allowed & number.gt(0) & number.lt(2**63) & number.mod(1).eq(0)
    parsed = number.where(allowed).astype("Int64" if positive_integer else "Float64")
    return parsed, {
        "blank": int(series.isna().sum() + series.str.strip().eq("").sum()),
        "literal_na": int(series.str.strip().str.casefold().eq("n/a").sum()),
        "nonnumeric": int((value.notna() & ~finite).sum()),
        "invalid_numeric": int((finite & ~allowed.fillna(False)).sum()),
    }


def read_raw(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return pd.read_csv(file, dtype="string", keep_default_na=False)


def prepare(raw):
    if list(raw.columns) != list(COLUMNS):
        raise ValueError("Unexpected SCMS column order or names.")
    raw = raw.rename(columns=COLUMNS)
    cleaned = raw.apply(with_missing)
    duplicate = raw.duplicated(keep="first")
    if cleaned.loc[~duplicate, "source_id"].isna().any():
        raise ValueError("Missing source ID. Review source provenance.")
    if cleaned.loc[~duplicate, "source_id"].duplicated().any():
        raise ValueError("Conflicting records share a source ID. Review before cleaning.")

    date_audit, number_audit = {}, {}
    for field in DATES:
        cleaned[field], date_audit[field] = parse_dates(raw[field])
    for field in (*DECIMALS, "line_quantity", "units_per_pack"):
        cleaned[field], number_audit[field] = parse_numbers(
            raw[field], positive_integer=field in {"line_quantity", "units_per_pack"},
        )
    # Normalize cosmetic variation without guessing that similar legal names are the same vendor.
    cleaned["vendor_key"] = cleaned["vendor"].str.casefold()
    reasons = pd.Series(pd.NA, index=raw.index, dtype="string")
    for label, mask in (
        ("exact_duplicate", duplicate),
        ("missing_or_invalid_line_quantity", cleaned["line_quantity"].isna()),
        ("unusable_scheduled_or_actual_date", cleaned["scheduled_date"].isna() | cleaned["delivered_date"].isna()),
    ):
        reasons = reasons.mask(reasons.isna() & mask, label)
    removed = pd.DataFrame({"source_id": cleaned["source_id"], "csv_record": np.arange(len(raw)) + 2,
                            "reason": reasons}).loc[reasons.notna()]
    kept = cleaned.loc[reasons.isna()].copy()
    if kept.empty:
        raise ValueError("No usable SCMS records remain.")
    kept["delay_days"] = (kept["delivered_date"] - kept["scheduled_date"]).dt.days
    kept["late_delivery"] = kept["delay_days"].gt(0).astype("int8")
    kept["extreme_delay"] = kept["delay_days"].abs().gt(EXTREME_ABS_DAYS)
    kept["po_sent_after_schedule"] = kept["po_sent_date"].gt(kept["scheduled_date"])
    kept["recorded_before_delivery"] = kept["recorded_date"].lt(kept["delivered_date"])

    distinct_name_pairs = pd.DataFrame({"vendor": raw["vendor"], "key": cleaned["vendor_key"]}).drop_duplicates()
    variations = distinct_name_pairs.groupby("key")["vendor"].nunique()
    audit = {
        "input_rows": len(raw),
        "cleaned_rows": len(kept),
        "removed_rows": len(removed),
        "removed_by_reason": {str(k): int(v) for k, v in reasons.value_counts().items()},
        "date_issues": date_audit,
        "numeric_issues": number_audit,
        "retained_missing": {name: int(n) for name, n in kept.isna().sum().items() if n},
        "vendor_literal_names": int(raw["vendor"].nunique()),
        "vendor_normalized_keys": int(kept["vendor_key"].nunique()),
        "vendor_keys_with_multiple_spellings": int(variations.gt(1).sum()),
        "repeated_order_shipment_lines_retained": int(kept.duplicated(["order_id", "shipment_id"]).sum()),
        "retained_matches_ignoring_source_id": int(raw.loc[kept.index].drop(columns="source_id").duplicated().sum()),
        "schedule_anomalies": {
            "po_sent_after_schedule": int(kept["po_sent_after_schedule"].sum()),
            "recorded_before_delivery": int(kept["recorded_before_delivery"].sum()),
        },
        "class_counts": {"not_late": int(kept["late_delivery"].eq(0).sum()), "late": int(kept["late_delivery"].sum())},
        "outlier_rule": f"abs(delay_days) > {EXTREME_ABS_DAYS}",
        "early_outliers_retained": int(kept["delay_days"].lt(-EXTREME_ABS_DAYS).sum()),
        "late_outliers_retained": int(kept["delay_days"].gt(EXTREME_ABS_DAYS).sum()),
    }
    return kept, removed, audit


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run():
    source = metadata()
    path = ROOT / source["local_path"]
    digest = verify(path, source)
    raw = read_raw(path)
    if len(raw) != source["expected_rows"]:
        raise ValueError("SCMS record count does not match the pinned metadata.")
    cleaned, removed, audit = prepare(raw)
    verify(path, source)
    audit.update(source_sha256=digest, cleaned_columns=len(cleaned.columns))
    PROCESSED.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(PROCESSED / CLEANED_NAME, index=False, date_format="%Y-%m-%d")
    cleaned.loc[:, [*GROUP_KEYS, *CANDIDATES]].to_csv(PROCESSED / CANDIDATES_NAME, index=False)
    cleaned.loc[:, [*GROUP_KEYS, *OUTCOMES]].to_csv(PROCESSED / OUTCOMES_NAME, index=False)
    removed.to_csv(PROCESSED / "scms_removed_records.csv", index=False)
    write_json(PROCESSED / "scms_cleaning_audit.json", audit)
    write_json(PROCESSED / "scms_column_roles.json", {
        "grouping_and_join_only": list(GROUP_KEYS),
        "conditional_candidates": list(CANDIDATES),
        "outcomes_and_outcome_diagnostics": list(OUTCOMES),
        "descriptive_or_timing_unverified": [name for name in cleaned if name not in (*GROUP_KEYS, *CANDIDATES, *OUTCOMES)],
    })
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(run(), ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
