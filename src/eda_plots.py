"""Stage 3 plotting utilities for InterCheck EDA.

Why this exists: separates Matplotlib visualization logic from data aggregation
so charts can be regenerated cleanly in headless mode (Agg backend) with a
consistent, colorblind-friendly palette.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


# Clean academic / medical-tech palette (consistent across all Stage 3 plots)
PALETTE = {
    "primary": "#0F766E",      # teal-700
    "secondary": "#4F46E5",    # indigo-600
    "muted": "#64748B",        # slate-500
    "major": "#DC2626",        # red-600
    "moderate": "#D97706",     # amber-600
    "minor": "#2563EB",        # blue-600
    "unknown": "#94A3B8",      # slate-400
    "ok": "#0D9488",           # teal-600
    "not_found": "#CBD5E1",    # slate-300
    "other": "#F59E0B",        # amber-500
}


def _configure_style() -> None:
    plt.rcParams.update({
        "figure.dpi": 150,
        "savefig.dpi": 180,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "font.size": 10,
    })


def plot_partners_long_tail(
    degrees: np.ndarray,
    stats: dict[str, Any],
    out_path: Path,
) -> None:
    """Save a two-panel plot of partners per drug (rank-degree tail + log-x histogram)."""
    _configure_style()
    sorted_deg = np.sort(degrees)[::-1]
    ranks = np.arange(1, len(sorted_deg) + 1)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))

    # Panel A: Rank-frequency long tail
    ax1.plot(ranks, sorted_deg, color=PALETTE["primary"], linewidth=2)
    ax1.fill_between(ranks, sorted_deg, color=PALETTE["primary"], alpha=0.15)
    ax1.set_yscale("log")
    ax1.set_title("Partners per Drug (Long-Tail Rank Curve)")
    ax1.set_xlabel("Drug rank (sorted by number of DDInter partners)")
    ax1.set_ylabel("Number of partners (log scale)")
    ax1.annotate(
        f"Top 10% drugs ({stats['top_10pct_drugs_count']}) hold\n"
        f"{stats['top_10pct_degree_share_pct']}% of partner edges\n"
        f"Max = {stats['max']:,}",
        xy=(1, stats["max"]),
        xytext=(len(ranks) * 0.28, stats["max"] * 0.45),
        arrowprops={"arrowstyle": "->", "color": PALETTE["muted"]},
        fontsize=9,
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "alpha": 0.9},
    )

    # Panel B: Distribution of partner counts on log-spaced bins
    max_deg = max(int(degrees.max()), 2)
    bins = np.logspace(0, np.log10(max_deg * 1.05), 25)
    ax2.hist(degrees, bins=bins, color=PALETTE["secondary"], edgecolor="white", alpha=0.88)
    ax2.set_xscale("log")
    ax2.axvline(stats["median"], color=PALETTE["major"], linestyle="--", linewidth=1.8,
                label=f"Median = {stats['median']:.0f}")
    ax2.axvline(stats["mean"], color=PALETTE["moderate"], linestyle=":", linewidth=2.0,
                label=f"Mean = {stats['mean']:.1f}")
    ax2.set_title("Distribution of Partner Counts (Log Bins)")
    ax2.set_xlabel("Partners per drug (log scale)")
    ax2.set_ylabel("Number of drugs")
    ax2.legend(frameon=True)

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_severity_distribution(severity: dict[str, Any], out_path: Path) -> None:
    """Save bar chart of DDInter pair severity distribution."""
    _configure_style()
    rows = severity["rows"]
    labels = [r["severity"] for r in rows]
    counts = [r["n_pairs"] for r in rows]
    pcts = [r["pct_all_pairs"] for r in rows]
    colors = [
        PALETTE["major"],
        PALETTE["moderate"],
        PALETTE["minor"],
        PALETTE["unknown"],
    ]

    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    bars = ax.bar(labels, counts, color=colors, width=0.58, edgecolor="white")
    ax.set_title("DDInter v1 Unique Pair Severity Distribution (n = 160,235)")
    ax.set_ylabel("Number of unique drug pairs")
    ax.set_ylim(0, max(counts) * 1.18)

    for bar, cnt, pct in zip(bars, counts, pcts):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + max(counts) * 0.02,
            f"{cnt:,}\n({pct:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="bold",
        )

    ax.text(
        0.98,
        0.95,
        f"Known severity (excl. Unknown): {severity['known_severity_pairs']:,}\n"
        f"Binary Major share: {severity['binary_major_rate_pct']:.2f}%",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=9,
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#F8FAFC", "edgecolor": "#CBD5E1"},
    )

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_pairs_by_source_file(source_files: dict[str, Any], out_path: Path) -> None:
    """Save two-panel chart of pairs per DDInter source file and file overlap count."""
    _configure_style()
    per_file = source_files["per_file_rows"]
    codes = [r["source_file"] for r in per_file]
    exclusive = np.array([r["exclusive_pairs"] for r in per_file])
    shared = np.array([r["shared_pairs"] for r in per_file])

    mult = source_files["multiplicity_rows"]
    mult_labels = [f"{r['n_source_files']} file(s)" for r in mult]
    mult_counts = [r["n_pairs"] for r in mult]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))

    # Panel A: Per source file (exclusive vs shared across multiple files)
    ax1.bar(codes, exclusive, label="Unique to this file", color=PALETTE["primary"])
    ax1.bar(codes, shared, bottom=exclusive, label="Also present in other files", color=PALETTE["secondary"], alpha=0.8)
    ax1.set_title("Pairs by DDInter Source File (ATC Code Letter)")
    ax1.set_xlabel("Source file code (ddinter_downloads_code_*.csv)")
    ax1.set_ylabel("Number of unique pairs appearing in file")
    ax1.legend(frameon=True)
    for idx, (ex, sh) in enumerate(zip(exclusive, shared)):
        total = ex + sh
        ax1.text(idx, total + 1200, f"{total:,}", ha="center", va="bottom", fontsize=8.5)
    ax1.set_ylim(0, max(exclusive + shared) * 1.15)

    # Panel B: Multiplicity (how many source files each unique pair appeared in)
    bars2 = ax2.bar(mult_labels, mult_counts, color=PALETTE["muted"], width=0.55)
    ax2.set_title("Source File Overlap per Unique Pair")
    ax2.set_xlabel("Number of source files containing the pair")
    ax2.set_ylabel("Number of unique pairs")
    ax2.set_ylim(0, max(mult_counts) * 1.16)
    for bar, cnt in zip(bars2, mult_counts):
        pct = 100.0 * cnt / source_files["total_unique_pairs"]
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + max(mult_counts) * 0.02,
            f"{cnt:,}\n({pct:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=9,
        )

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_drugs_with_few_partners(buckets: list[dict[str, Any]], out_path: Path) -> None:
    """Save bar chart highlighting drugs with few partners across degree buckets."""
    _configure_style()
    labels = [r["partner_bucket"] for r in buckets]
    counts = [r["n_drugs"] for r in buckets]
    pcts = [r["pct_drugs"] for r in buckets]
    colors = [
        PALETTE["major"] if lbl in ("1", "2-5") else PALETTE["primary"]
        for lbl in labels
    ]

    fig, ax = plt.subplots(figsize=(9.2, 4.8))
    bars = ax.bar(labels, counts, color=colors, width=0.62, edgecolor="white")
    ax.set_title("DDInter Drugs by Partner Count Bucket (Highlighting <=5 Partners)")
    ax.set_xlabel("Number of recorded DDInter partners")
    ax.set_ylabel("Number of drugs")
    ax.set_ylim(0, max(counts) * 1.18)

    for bar, cnt, pct in zip(bars, counts, pcts):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + max(counts) * 0.02,
            f"{cnt}\n({pct:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=9,
        )

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_indian_ingredient_coverage(indian: dict[str, Any], out_path: Path) -> None:
    """Save two-panel chart: match coverage + top 20 unmatched Indian ingredients."""
    _configure_style()
    summary = indian["summary"]
    top20 = indian["top_unmatched"][:20]

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(13.5, 6.2), gridspec_kw={"width_ratios": [1.0, 1.55]}
    )

    # Panel A: Matched vs Unmatched by unique names and by product mentions
    categories = ["Unique ingredient\nnames (n=1,721)", "Product-ingredient\nmentions (n=367,010)"]
    matched_pcts = [summary["matched_names_pct"], summary["matched_mentions_pct"]]
    unmatched_pcts = [100.0 - m for m in matched_pcts]

    ax1.bar(categories, matched_pcts, label="Matched to DDInter", color=PALETTE["ok"], width=0.5)
    ax1.bar(
        categories,
        unmatched_pcts,
        bottom=matched_pcts,
        label="Not matched to DDInter",
        color=PALETTE["not_found"],
        width=0.5,
    )
    ax1.set_ylim(0, 108)
    ax1.set_ylabel("Percentage (%)")
    ax1.set_title("Indian Ingredient Match Coverage in DDInter")
    ax1.legend(loc="lower right", frameon=True)
    for idx, (m_pct, u_pct) in enumerate(zip(matched_pcts, unmatched_pcts)):
        ax1.text(idx, m_pct / 2, f"{m_pct:.1f}%", ha="center", va="center", color="white", fontweight="bold")
        ax1.text(idx, m_pct + u_pct / 2, f"{u_pct:.1f}%", ha="center", va="center", color="#1E293B", fontweight="bold")

    # Panel B: Top 20 unmatched ingredients by product count, colored by PubChem availability
    names = [r["ingredient"] for r in top20][::-1]
    counts = [r["n_products"] for r in top20][::-1]
    bar_colors = [
        PALETTE["secondary"] if r["pubchem_status"] == "ok" else PALETTE["muted"]
        for r in top20[::-1]
    ]

    bars = ax2.barh(names, counts, color=bar_colors, height=0.72)
    ax2.set_title("Top 20 Unmatched Indian Ingredients by Product Count")
    ax2.set_xlabel("Number of products in Indian Medicine Dataset")
    ax2.set_xlim(0, max(counts) * 1.16)
    for bar, cnt in zip(bars, counts):
        ax2.text(
            bar.get_width() + max(counts) * 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"{cnt:,}",
            va="center",
            fontsize=8.5,
        )

    from matplotlib.patches import Patch
    legend_handles = [
        Patch(facecolor=PALETTE["secondary"], label="PubChem SMILES available (ok)"),
        Patch(facecolor=PALETTE["muted"], label="PubChem not found"),
    ]
    ax2.legend(handles=legend_handles, loc="lower right", frameon=True)

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_pubchem_coverage(pubchem: dict[str, Any], out_path: Path) -> None:
    """Save stacked percentage bar chart of PubChem lookup coverage."""
    _configure_style()
    tables = pubchem["tables"]
    label_map = {
        "pubchem_ddinter_lookup": f"DDInter lookup names\n(n={tables[0]['total']:,})",
        "ddinter_drugs_joined": f"DDInter drugs (all IDs)\n(n={tables[1]['total']:,})",
        "pubchem_indian_lookup": f"Indian ingredients\n(n={tables[2]['total']:,})",
    }
    labels = [label_map[t["dataset"]] for t in tables]
    ok_pcts = np.array([100.0 * t["ok"] / t["total"] for t in tables])
    nf_pcts = np.array([100.0 * t["not_found"] / t["total"] for t in tables])
    other_pcts = np.array([100.0 * t["other"] / t["total"] for t in tables])

    fig, ax = plt.subplots(figsize=(9.0, 4.8))
    ax.bar(labels, ok_pcts, label="ok (SMILES returned)", color=PALETTE["ok"], width=0.5)
    ax.bar(labels, nf_pcts, bottom=ok_pcts, label="not_found", color=PALETTE["not_found"], width=0.5)
    ax.bar(
        labels,
        other_pcts,
        bottom=ok_pcts + nf_pcts,
        label="other (failed)",
        color=PALETTE["other"],
        width=0.5,
    )
    ax.set_ylim(0, 108)
    ax.set_ylabel("Percentage of entries (%)")
    ax.set_title("PubChem Structure Lookup Coverage", pad=28)
    ax.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, 1.01),
        ncol=3,
        frameon=True,
    )

    for idx, t in enumerate(tables):
        ax.text(
            idx,
            ok_pcts[idx] / 2,
            f"{t['ok']:,}\n({ok_pcts[idx]:.1f}%)",
            ha="center",
            va="center",
            color="white",
            fontweight="bold",
            fontsize=9.5,
        )
        ax.text(
            idx,
            ok_pcts[idx] + nf_pcts[idx] / 2,
            f"{t['not_found']:,}\n({nf_pcts[idx]:.1f}%)",
            ha="center",
            va="center",
            color="#1E293B",
            fontsize=9,
        )

    pair_cov = pubchem["pair_pre_rdkit_coverage"]
    ax.text(
        0.5,
        -0.18,
        f"Pre-RDKit pair coverage (both drugs ok in PubChem): "
        f"{pair_cov['all_pairs_both_pubchem_ok']:,}/{pair_cov['all_pairs_total']:,} all pairs "
        f"({pair_cov['all_pairs_both_pubchem_ok_pct']:.2f}%) | "
        f"{pair_cov['known_severity_pairs_both_pubchem_ok']:,}/{pair_cov['known_severity_pairs_total']:,} "
        f"known-severity pairs ({pair_cov['known_severity_pairs_both_pubchem_ok_pct']:.2f}%)",
        transform=ax.transAxes,
        ha="center",
        va="top",
        fontsize=9,
        color="#334155",
    )

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
