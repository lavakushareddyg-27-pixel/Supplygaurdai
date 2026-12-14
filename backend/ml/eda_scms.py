"""Generate local SCMS charts and descriptive statistics from the cleaned snapshot."""
import argparse
import json
from pathlib import Path
from textwrap import shorten

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np
import pandas as pd
import seaborn as sns

from backend.ml.download_data import ROOT, metadata
from backend.ml.preprocess_scms import CLEANED_NAME, DATES, PROCESSED, write_json


CHART_DIR = ROOT / "outputs" / "scms_eda"
BLUE, TEAL, ORANGE, INK, MUTED = "#245EDC", "#008577", "#B44B23", "#162844", "#546783"
CORRELATION_FIELDS = {
    "units_per_pack": "Units / pack",
    "line_quantity": "Line quantity",
    "line_value": "Line value",
    "pack_price": "Pack price",
    "unit_price": "Unit price",
    "weight_kg": "Weight",
    "freight_usd": "Freight",
    "insurance_usd": "Insurance",
}


def heading(figure, title, subtitle):
    figure.text(0.07, 0.94, title, fontsize=20, fontweight="bold", color=INK)
    figure.text(0.07, 0.887, subtitle, fontsize=11, color=MUTED)


def save(figure, output, filename, note):
    figure.text(0.07, 0.022, note, fontsize=9, color=MUTED)
    figure.savefig(output / filename, dpi=155, facecolor="white")
    plt.close(figure)


def bar_chart(output, filename, title, subtitle, counts, xlabel, note, color=BLUE, label_format=",.0f"):
    fig, ax = plt.subplots(figsize=(9.7, 5.7))
    fig.subplots_adjust(left=0.26, right=0.91, bottom=0.15, top=0.82)
    heading(fig, title, subtitle)
    sns.barplot(x=counts.to_numpy(), y=counts.index, ax=ax, color=color)
    ax.set(xlabel=xlabel, ylabel=None, xlim=(0, counts.max() * 1.20))
    ax.bar_label(ax.containers[0], labels=[format(value, label_format) for value in counts], padding=5, color=INK)
    sns.despine(ax=ax, left=True)
    save(fig, output, filename, note)


def delays_plot(frame, output):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.6), gridspec_kw={"width_ratios": [1, 1]})
    fig.subplots_adjust(left=0.08, right=0.96, bottom=0.18, top=0.76, wspace=0.36)
    heading(fig, "Delivery delays cluster around the schedule",
            "Actual delivery date minus scheduled delivery date · complete line-item cohort")
    values = frame["delay_days"]
    for ax, observations, bins, title in (
        (axes[0], values, np.arange(values.min(), values.max() + 9, 8), "Full observed range (log count)"),
        (axes[1], values[values.between(-30, 30)], np.arange(-30.5, 31.5, 1), "Detail · −30 to +30 days (log count)"),
    ):
        frequency, edges = np.histogram(observations, bins=bins)
        occupied = frequency > 0
        ax.bar(edges[:-1][occupied], frequency[occupied] - 0.75, width=np.diff(edges)[occupied],
               align="edge", bottom=0.75, color=BLUE)
        ax.set_yscale("log")
        ax.set_ylim(0.75, frequency.max() * 1.5)
        ax.axvline(0, ls="--", lw=1.4, color=ORANGE)
        ax.set(title=title, xlabel="Days relative to schedule", ylabel="Line items")
    sns.despine(fig)
    save(fig, output, "01_delay_distribution.png", "Negative values indicate early delivery. Both panels use logarithmic counts.")


def grouped(frame, name):
    labels = frame[name].fillna("Missing / not applicable")
    return frame.groupby(labels)["late_delivery"].agg(lines="size", late_lines="sum").assign(
        late_rate=lambda table: table["late_lines"] / table["lines"])


def supplier_plot(vendors, baseline, output):
    sample = vendors[vendors["lines"].ge(100)].nlargest(12, "lines").sort_values("late_rate", ascending=False)
    if sample.empty:
        return
    fig, ax = plt.subplots(figsize=(11.5, 7.4))
    fig.subplots_adjust(left=0.42, right=0.90, bottom=0.13, top=0.83)
    heading(fig, "Supplier delivery reliability",
            "Observed late line-item share for the highest-volume suppliers with at least 100 lines")
    labels = [shorten(name, width=45, placeholder="…") for name in sample.index]
    positions = np.arange(len(sample))
    ax.hlines(positions, 0, sample["late_rate"], color="#B7C9EB", linewidth=2)
    ax.scatter(sample["late_rate"], positions, s=57, color=BLUE, zorder=3)
    ax.axvline(baseline, color=ORANGE, linestyle="--", label=f"All line items · {baseline:.1%}")
    for y, (_, row) in enumerate(sample.iterrows()):
        ax.annotate(f"{row.late_rate:.1%} · n={row.lines:,.0f}", (row.late_rate, y),
                    xytext=(7, 0), textcoords="offset points", va="center", color=INK, fontsize=9)
    ax.set(yticks=positions, yticklabels=labels, xlim=(0, max(sample["late_rate"].max(), baseline) + 0.12),
           xlabel="Share of lines delivered after schedule")
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.legend(loc="lower right", frameon=False)
    sns.despine(ax=ax, left=True)
    save(fig, output, "02_supplier_reliability.png",
         "Descriptive, unadjusted rates. Product mix, routes, repeated lines and historical conditions can differ.")


def monthly_plot(frame, output):
    month = frame["delivered_date"].dt.to_period("M")
    monthly = frame.groupby(month)["late_delivery"].agg(lines="size", late_rate="mean")
    months = pd.period_range(month.min(), month.max(), freq="M")
    monthly = monthly.reindex(months)
    x = months.to_timestamp()
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(11, 6.6))
    fig.subplots_adjust(left=0.10, right=0.93, bottom=0.13, top=0.82, hspace=0.28)
    heading(fig, "Monthly delivery volume and late share",
            "Grouped by actual delivery month · counts and rates use shipment line items")
    axes[0].bar(x, monthly["lines"], width=23, color=BLUE)
    axes[0].set_ylabel("Line items")
    axes[1].plot(x, monthly["late_rate"], color=TEAL, linewidth=1.5, marker=".", markersize=2.5)
    axes[1].set_ylabel("Late share")
    axes[1].yaxis.set_major_formatter(PercentFormatter(1))
    sns.despine(fig)
    save(fig, output, "06_monthly_trends.png", "Months without rows have no rate. The first and last months may be partial.")
    return monthly


def correlation_plot(frame, output):
    features = frame.loc[:, list(CORRELATION_FIELDS)].rename(columns=CORRELATION_FIELDS)
    observed = features.notna().astype("int64")
    pair_counts = observed.T @ observed
    correlation = features.corr(method="spearman", min_periods=100)
    mask = np.triu(np.ones(correlation.shape, dtype=bool), k=1)
    fig, ax = plt.subplots(figsize=(10, 7.5))
    fig.subplots_adjust(left=0.19, right=0.93, bottom=0.20, top=0.79)
    heading(fig, "Correlations among numeric fields",
            "Spearman rank correlations · pairwise available records · minimum 100 pairs")
    sns.heatmap(correlation, mask=mask, vmin=-1, vmax=1, center=0, cmap="vlag", annot=True,
                fmt=".2f", linewidths=0.7, cbar_kws={"label": "Spearman ρ", "shrink": 0.8}, ax=ax)
    ax.tick_params(axis="x", labelrotation=35)
    ax.tick_params(axis="y", labelrotation=0)
    save(fig, output, "08_feature_correlations.png",
         "Commercial totals and realized freight measures are descriptive here. Outcomes are excluded.")
    return correlation, pair_counts


def run(chart_dir: Path = CHART_DIR):
    audit = json.loads((PROCESSED / "scms_cleaning_audit.json").read_text(encoding="utf-8"))
    if audit["source_sha256"] != metadata()["sha256"]:
        raise ValueError("Run preprocessing against the pinned SCMS file before generating charts.")
    frame = pd.read_csv(PROCESSED / CLEANED_NAME, dtype={"source_id": "string", "order_id": "string", "shipment_id": "string"},
                        keep_default_na=False, na_values=[""], parse_dates=list(DATES))
    if len(frame) != audit["cleaned_rows"]:
        raise ValueError("The cleaned record count differs from the cleaning audit.")
    chart_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", font="DejaVu Sans", rc={
        "axes.labelcolor": INK, "axes.titlecolor": INK, "xtick.color": MUTED,
        "ytick.color": MUTED, "grid.color": "#E7EDF5", "axes.axisbelow": True,
    })
    vendors = grouped(frame, "vendor_key")
    display_names = frame.dropna(subset=["vendor_key"]).drop_duplicates("vendor_key").set_index("vendor_key")["vendor"]
    vendors = vendors.rename(index=display_names.to_dict())
    modes = grouped(frame, "shipment_mode").sort_values("lines", ascending=False)
    countries = frame["country"].fillna("Missing / not applicable").value_counts()
    categories = frame["product_group"].fillna("Missing / not applicable").value_counts()
    missing = frame.isna().mean().loc[lambda x: x.gt(0)].sort_values(ascending=False)
    delay = frame["delay_days"]
    late_rate = float(frame["late_delivery"].mean())

    delays_plot(frame, chart_dir)
    supplier_plot(vendors, late_rate, chart_dir)
    bar_chart(chart_dir, "03_shipment_modes.png", "Shipment modes", "Reported transport modes · all line items",
              modes["lines"], "Line items", "N/A source values appear as Missing / not applicable.")
    bar_chart(chart_dir, "04_countries.png", "Destination countries", "12 highest-volume destinations by recorded line items",
              countries.head(12), "Line items", f"The source contains {len(countries)} destination labels. Counts are not shipment totals.", TEAL)
    bar_chart(chart_dir, "05_product_categories.png", "Product categories", "Source product group · all line items",
              categories, "Line items", "Category codes are retained from the source extract.")
    monthly = monthly_plot(frame, chart_dir)
    bar_chart(chart_dir, "07_missing_values.png", "Missing values after cleaning",
              "Fields with missing values · share of retained line items",
              missing.mul(100).rename(index=lambda label: label.replace("_", " ")), "Missing (%)",
              "Order and quotation dates include placeholders. Freight and weight include text references or notes.",
              ORANGE, ".1f")
    correlation, counts = correlation_plot(frame, chart_dir)
    peak = monthly["lines"].idxmax()
    summary = {
        "source_sha256": audit["source_sha256"], "rows": len(frame),
        "unique_orders": int(frame["order_id"].nunique()), "unique_shipments": int(frame["shipment_id"].nunique()),
        "class_counts": audit["class_counts"], "late_rate": late_rate,
        "delay_days": {str(k): float(v) for k, v in delay.describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95]).items()},
        "late_line_median_days": float(delay[delay.gt(0)].median()),
        "top_countries": {str(k): int(v) for k, v in countries.head(12).items()},
        "product_groups": {str(k): int(v) for k, v in categories.items()},
        "shipment_modes": json.loads(modes.to_json(orient="index")),
        "vendor_groups_at_least_100_lines": int(vendors["lines"].ge(100).sum()),
        "vendor_rates": json.loads(vendors.sort_values("lines", ascending=False).to_json(orient="index")),
        "delivery_months_with_records": int(monthly["lines"].notna().sum()),
        "peak_month": str(peak), "peak_month_lines": int(monthly.loc[peak, "lines"]),
        "missing_counts": audit["retained_missing"],
        "spearman_correlations": json.loads(correlation.to_json()),
        "correlation_pair_counts": json.loads(counts.to_json()),
    }
    write_json(PROCESSED / "scms_eda_statistics.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    stats = run()
    print(f'Chart directory: {CHART_DIR}. {stats["rows"]:,} lines, {stats["late_rate"]:.2%} late.')


if __name__ == "__main__":
    main()
