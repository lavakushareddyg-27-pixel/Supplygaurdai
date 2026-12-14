# SCMS cleaning and exploratory analysis

## Run locally

The scripts use Pandas and NumPy for deterministic parsing and summaries, and Matplotlib and Seaborn for charts. Use the project environment and run from the repository root in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\ml\requirements.txt
.\.venv\Scripts\python.exe -m backend.ml.download_data --verify-only
.\.venv\Scripts\python.exe -m backend.ml.preprocess_scms
.\.venv\Scripts\python.exe -m backend.ml.eda_scms
.\.venv\Scripts\python.exe -m pytest -q backend\tests
```

The two notebooks use the same functions. Open [01_data_cleaning.ipynb](../notebooks/01_data_cleaning.ipynb) and [02_eda.ipynb](../notebooks/02_eda.ipynb) in a Jupyter-compatible editor and select the project environment as the Python kernel. The backend test suite can run without the analytics dependencies, in which case the preprocessing module's tests are skipped. The checks against the genuine snapshot require the acquired file.

The source CSV stays in `data/raw/` and its SHA-256 is checked before and after preprocessing. All processed CSVs and JSON reports are local under `data/processed/`. The generated PNGs are under `outputs/scms_eda/`. Both directories are ignored by Git. The source-specific rights discrepancy remains unresolved and raw and derived datasets are kept private. [Dataset provenance and licensing](dataset_details.md)

## Rules and audit

| Case | Treatment |
| --- | --- |
| Blanks, literal N/A and date placeholders | Set to missing in the affected fields. Count date placeholders and invalid dates separately |
| Freight or weight reference or accounting note | Set the numeric field to missing. Retain the original term in the raw CSV and count rejected numeric inputs |
| Quantities | Require a positive integer line quantity for the analysis table. An invalid pack size becomes missing |
| Vendor name | Normalize Unicode and whitespace and use a case-folded group key. Preserve a display name and the original source. Similar legal names require separate entity-resolution evidence |
| Duplicate record | Remove only exact source-row repeats. A conflicting repeated source ID stops the run for review. Preserve separate IDs and repeated shipment/order lines |
| Missing or invalid target dates | Exclude the row with an audit reason. Keep other invalid optional dates as missing |
| Extreme delay | Flag absolute delays greater than 30 days. Keep them in counts and charts |

`delay_days` is actual delivery minus scheduled delivery in calendar days. `late_delivery` is 1 when that difference is positive. Early and same-day records are class 0. The outlier threshold is a fixed descriptive rule.

| Local artifact | Contents |
| --- | --- |
| `scms_cleaned.csv` | Typed and normalized analysis data with outcomes and diagnostic flags |
| `scms_candidate_features.csv` | Conditional candidates with source, order and shipment keys for joins and grouping |
| `scms_outcomes.csv` | The same keys with the actual and recorded dates, delay, target and outlier flag |
| `scms_column_roles.json` | Explicit grouping, candidate, outcome, and descriptive roles |
| `scms_removed_records.csv` | Excluded IDs, CSV record positions and reasons. Header only when nothing is removed |
| `scms_cleaning_audit.json` | Row reconciliation, missing/invalid input counts, retained repeats, chronology and outlier counts |
| `scms_eda_statistics.json` | Segment counts and rates, date and delay summaries, pairwise correlations and sample counts |

The candidate projection is a review list. Confirm schedule versions and feature availability at the scoring cutoff before modeling. Group related orders and shipments across time splits. Outcome fields and realized freight, weight and insurance stay out of candidates. These scripts apply parsing and fixed rules. Imputation, encoders, scalers, feature selection and model fitting are deferred.

## Findings from the pinned snapshot

- Cleaning retained **10,324 of 10,324** lines. The file had zero exact duplicates, zero unusable line quantities and zero unusable outcome dates. It retained 3,294 lines beyond the first line per order/shipment pair and four matching records beyond the first when ignoring the unique ID.
- The file has **1,186 late lines (11.49%)** and **9,138 early or same-day lines (88.51%)**. The median across all lines was zero days. The median among late lines was 12 days.
- The observed range was −372 to +192 days. The fixed filter flagged 903 early and 230 late extremes. All are included.
- The parsed PO-sent date is missing on 5,732 lines. Numeric freight is missing on 4,126 and numeric weight on 3,952. The absence of a numeric freight value does not indicate free freight.
- ARV accounts for 8,550 lines (82.8%). Air accounts for 6,113 lines (59.2%). The observed late share differs by mode, including 9.6% for air and 17.5% for ocean, with 6,113 and 371 lines respectively. These are unadjusted comparisons.
- South Africa had the most lines (1,406). August 2014 was the largest observed actual-delivery month (236 lines).
- Eleven vendor groups met the 100-line reporting threshold. `SCMS from RDC` is a source vendor label and alone accounts for 5,404 lines. Supplier late shares are historical line-item descriptions. They depend on mix, timing, and the repetition of lines within orders.
- The Spearman correlation between line value and insurance was about 0.99 among paired records. This describes rank association in the extract. The timing and pricing relationship would need verification before either field could inform a model.
