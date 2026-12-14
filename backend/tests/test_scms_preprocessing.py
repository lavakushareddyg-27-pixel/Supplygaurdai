import pytest

pd = pytest.importorskip("pandas", reason="Install backend/ml/requirements.txt to test SCMS preprocessing.")
pytest.importorskip("numpy")

from backend.ml import preprocess_scms as scms
from backend.ml.download_data import ROOT, metadata


def row(source_id="1", **overrides):
    values = dict.fromkeys(scms.COLUMNS, "")
    values.update({
        "ID": source_id, "Vendor": "Example Vendor", "Scheduled Delivery Date": "10-Jun-10",
        "Delivered to Client Date": "11-Jun-10", "Line Item Quantity": "5",
        "Unit of Measure (Per Pack)": "30", "PO / SO #": "PO-39", "ASN/DN #": "ASN-39",
    })
    values.update(overrides)
    return values


def frame(*rows):
    return pd.DataFrame(rows, columns=list(scms.COLUMNS), dtype="string")


def test_normalization_and_missing_markers_do_not_impute():
    prepared, _, audit = scms.prepare(frame(
        row("1", **{"Vendor": " EXAMPLE\u00a0Vendor  ", "Weight (Kilograms)": "See ASN-9",
                    "Freight Cost (USD)": "Freight Included in Commodity Cost", "Dosage": "N/A",
                    "PQ First Sent to Client Date": "Pre-PQ Process", "PO Sent to Vendor Date": "N/A - From RDC"}),
        row("2", **{"Weight (Kilograms)": "0.5", "Freight Cost (USD)": "0", "PO Sent to Vendor Date": "6/8/10"}),
    ))
    first, second = prepared.iloc[0], prepared.iloc[1]
    assert first.vendor_key == second.vendor_key == "example vendor"
    assert audit["vendor_keys_with_multiple_spellings"] == 1
    assert audit["date_issues"]["pq_sent_date"]["placeholder_counts"] == {"Pre-PQ Process": 1}
    assert pd.isna(first.pq_sent_date) and pd.isna(first.po_sent_date)
    assert pd.isna(first.weight_kg) and pd.isna(first.freight_usd) and pd.isna(first.dosage)
    assert second.weight_kg == 0.5 and second.freight_usd == 0
    assert second.po_sent_date == pd.Timestamp("2010-06-08")


def test_true_duplicate_and_invalid_rows_have_specific_audit_reasons():
    genuine = row("1")
    cleaned, removed, audit = scms.prepare(frame(
        genuine, genuine, row("2"),
        row("3", **{"Line Item Quantity": "0"}),
        row("4", **{"Line Item Quantity": "-3"}),
        row("5", **{"Line Item Quantity": "2.4"}),
        row("6", **{"Line Item Quantity": "not captured"}),
        row("7", **{"Scheduled Delivery Date": "31-Feb-10"}),
        row("8", **{"Delivered to Client Date": "Date Not Captured"}),
        row("9", **{"Unit of Measure (Per Pack)": "-2"}),
        row("10", **{"Line Item Quantity": ""}),
    ))
    assert cleaned["source_id"].tolist() == ["1", "2", "9"]
    assert cleaned["order_id"].nunique() == cleaned["shipment_id"].nunique() == 1
    assert pd.isna(cleaned.iloc[-1].units_per_pack)
    assert removed["csv_record"].tolist() == [3, 5, 6, 7, 8, 9, 10, 12]
    assert audit["removed_by_reason"] == {
        "exact_duplicate": 1, "missing_or_invalid_line_quantity": 5, "unusable_scheduled_or_actual_date": 2,
    }
    assert audit["repeated_order_shipment_lines_retained"] == 2
    assert audit["retained_matches_ignoring_source_id"] == 1


def test_outcomes_include_same_day_and_preserve_extremes():
    source = frame(
        row("1", **{"Delivered to Client Date": "10-Jun-10"}),
        row("2", **{"Delivered to Client Date": "10-Jun-11"}),
        row("3", **{"Delivered to Client Date": "10-Jun-09"}),
    )
    cleaned, removed, audit = scms.prepare(source)
    assert cleaned["delay_days"].tolist() == [0, 365, -365]
    assert cleaned["late_delivery"].tolist() == [0, 1, 0]
    assert cleaned["extreme_delay"].tolist() == [False, True, True]
    assert removed.empty
    assert audit["early_outliers_retained"] == audit["late_outliers_retained"] == 1
    assert not set(scms.CANDIDATES).intersection((*scms.OUTCOMES, *scms.GROUP_KEYS))
    assert "freight_usd" not in scms.CANDIDATES
    assert "recorded_before_delivery" not in scms.CANDIDATES
    assert source.iloc[1]["Delivered to Client Date"] == "10-Jun-11"


def test_conflicting_source_ids_are_flagged():
    with pytest.raises(ValueError, match="Conflicting records"):
        scms.prepare(frame(row(), row(**{"Line Item Quantity": "99"})))


def test_genuine_snapshot_reconciles_and_outputs_keep_keys(tmp_path, monkeypatch):
    source = metadata()
    path = ROOT / source["local_path"]
    if not path.is_file():
        pytest.skip("Acquire the Git-ignored SCMS CSV first.")
    monkeypatch.setattr(scms, "PROCESSED", tmp_path)
    before = path.stat().st_mtime_ns
    audit = scms.run()
    assert path.stat().st_mtime_ns == before
    assert audit["source_sha256"] == source["sha256"]
    assert (audit["input_rows"], audit["cleaned_rows"], audit["removed_rows"]) == (10_324, 10_324, 0)
    assert audit["class_counts"] == {"not_late": 9138, "late": 1186}
    assert audit["retained_missing"]["freight_usd"] == 4126
    assert audit["retained_matches_ignoring_source_id"] == 4
    candidates = pd.read_csv(tmp_path / scms.CANDIDATES_NAME, dtype="string")
    outcomes = pd.read_csv(tmp_path / scms.OUTCOMES_NAME, dtype="string")
    assert tuple(candidates.columns) == (*scms.GROUP_KEYS, *scms.CANDIDATES)
    assert tuple(outcomes.columns) == (*scms.GROUP_KEYS, *scms.OUTCOMES)
    assert candidates[list(scms.GROUP_KEYS)].equals(outcomes[list(scms.GROUP_KEYS)])
    assert len(candidates) == len(outcomes) == audit["cleaned_rows"]
