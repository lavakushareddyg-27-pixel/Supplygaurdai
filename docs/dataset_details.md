# SCMS delivery history dataset

## Provenance, availability and rights

The AmeriGEOSS catalogue names USAID as publisher of **Supply Chain Shipment Pricing Data** and identifies the former USAID Data Library asset as `a3rc-nmf6`. The scope is historical health commodity shipments and pricing for supported programs, including antiretroviral medicines and HIV laboratory products. The catalogue cautions against deriving specific lead times or shipment costs from its line items. [AmeriGEOSS catalogue](https://data.amerigeoss.org/dataset/supply-chain-shipment-pricing-data)

On 13 December 2026, the catalogue and the user-supplied GitHub mirror were accessible. The catalogue's CSV link points to `data.usaid.gov`, which did not resolve from the workspace, so the USAID export could not be compared with the mirror. The acquired file comes from commit `137d18708d71e181dcfcd4ef34bc555d42a16314`. A Git blob hash computed over the retrieved bytes matched GitHub's published blob ID. This verifies the mirror artifact. [Pinned GitHub file](https://github.com/MSadriAghdam/Supply-Chain-Prediction_Neural-Network-ML/blob/137d18708d71e181dcfcd4ef34bc555d42a16314/SCMS_Delivery_History_Dataset.csv) · [Catalogue CSV endpoint](https://data.usaid.gov/api/views/a3rc-nmf6/rows.csv?accessType=DOWNLOAD)

The catalogue license field links to **CC BY-ND 4.0**. Its rights note instead describes **CC BY**, with the collecting partner retaining ownership and receiving attribution. The GitHub repository lists MIT, which does not establish that the mirror owner can license the dataset. Record the discrepancy as unresolved. This acquisition stores one unchanged local copy for inspection. Confirm dataset-specific rights and attribution with the publisher or rights holder before redistributing the data, publishing adapted data, or expanding its use. [Catalogue licensing fields](https://data.amerigeoss.org/dataset/supply-chain-shipment-pricing-data) · [CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/) · [Mirror repository](https://github.com/MSadriAghdam/Supply-Chain-Prediction_Neural-Network-ML)

## Acquisition and reproducibility

The original file is stored at `data/raw/SCMS_Delivery_History_Dataset.csv` and ignored by Git. It has **3,785,904 bytes**, a UTF-8 BOM, CR record delimiters and quoted multiline fields. Opening the file with `newline=""` lets the CSV parser distinguish line breaks inside fields from record boundaries. The expected SHA-256 is `918b992dd3e8d4b64d2a727b2c4ea607603d0c58f19484e73f7b78528c6a8673`.

Run from the repository root in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m backend.ml.download_data
.\.venv\Scripts\python.exe -m backend.ml.download_data --verify-only
.\.venv\Scripts\python.exe -m backend.ml.profile_scms
.\.venv\Scripts\python.exe -m pytest -q backend\tests
```

The downloader validates the pinned byte count and hash before placing a downloaded file in `data/raw/`. If the target exists, it verifies the file and reports mismatches without replacing it. No third-party Python packages or database connection are needed. The snapshot test reads the local file and skips in clean checkouts until the download succeeds. [Source and integrity metadata](scms_metadata.json) · [Full observed profile](scms_profile.json) · [Data dictionary](scms_data_dictionary.md)

## Observed records and quality

| Measure | Observed |
| --- | ---: |
| CSV data records | 10,324 |
| Columns | 33 |
| Blank cells | 287, all in `Line Item Insurance (USD)` |
| Unique row IDs | 10,324 |
| Exact duplicate rows | 0 |
| Distinct literal vendor names | 73 |
| Distinct `PO / SO #` values | 6,233 |
| Distinct `ASN/DN #` values and order/shipment pairs | 7,030 each |
| Distinct country labels | 43 |

The row grain is a shipment line item. One order or shipment can span multiple rows, so row counts measure line items. `Vendor` is the observed supplier name, with no separate stable supplier identifier. `PO / SO #` combines purchase and sales order identifiers in one field. Vendor and order counts reflect original strings without entity resolution.

| Date field | Parsed | First | Last | Explicit source markers |
| --- | ---: | --- | --- | --- |
| PQ First Sent to Client Date | 7,643 | 2009-01-04 | 2015-07-07 | 2,476 `Pre-PQ Process`, 205 `Date Not Captured` |
| PO Sent to Vendor Date | 4,592 | 2006-04-19 | 2015-08-24 | 5,404 `N/A - From RDC`, 328 `Date Not Captured` |
| Scheduled Delivery Date | 10,324 | 2006-05-02 | 2015-12-31 | None |
| Delivered to Client Date | 10,324 | 2006-05-02 | 2015-09-14 | None |
| Delivery Recorded Date | 10,324 | 2006-05-02 | 2015-09-14 | None |

The raw CSV stores strings. The profile reports logical types from column meaning and checks parseability. `Dosage` contains 1,736 literal `N/A` values and `Shipment Mode` contains 360. Weight has 3,952 nonnumeric entries and freight cost has 4,126, including cross-references and cost or capture notes. These are distinct from blanks or zeros. Four parsed PO-sent dates are later than scheduled delivery and three recording dates precede physical delivery. All values were retained as published in the mirror.

Comparing the two delivery fields as written gives 2,814 early, 6,324 same-day and 1,186 late line items, with actual minus scheduled ranging from −372 to +192 days. This describes the observed file. Multiple lines can reflect the same delivery and the schedule may reflect revisions, so these counts do not establish shipment-level performance or vendor reliability.

## Prediction-time availability and leakage

For a future delivery-delay use case, define the prediction time first, such as PO release. The dataset contains completed delivery records with retrospective reporting fields. It does not supply a versioned order snapshot showing when each value became available.

- **Outcome only.** Actual delivery can supply a target, such as actual date later than the schedule known at scoring time. Delivery recorded date, observed delay and any actual-date derivatives occur after the decision. Exclude them from inputs.
- **Require timestamp or version evidence.** Use the initial scheduled date, planned mode and agreed commercial terms only if their values were available at the chosen cutoff. The CSV cannot show whether a date reflects a later reschedule, a shipment mode changed, or a cost was finalized after dispatch.
- **Keep identifiers for grouping and audit.** A random row split can place related lines from the same order or ASN/DN in training and evaluation. Use a time-based split with order and shipment grouping. Any vendor or route history would need to use only prior outcomes available at the cutoff, with calculations fit using training data.
- **Exclude ambiguous realized fields by default.** Weight, freight, insurance, manufacturing site, first-line flags and cross-references can depend on shipment, invoicing or reporting. Establish actual availability before use. Treat missingness flags the same way.
- **Scope limits.** This is a historical program-specific delivered cohort. It cannot establish outcomes for open, cancelled or undelivered orders or current supplier performance. Lead times and total landed costs require more context and source fields.

The historical CSV and its metadata are separate from the synthetic operational seed and local application database.

The [SCMS analysis guide](scms_analysis.md) documents the later cleaning rules, retained records, local artifacts and notebook workflow.
