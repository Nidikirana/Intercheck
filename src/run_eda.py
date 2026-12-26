"""Stage 3 EDA runner: generates CSV tables, JSON summary, PNG plots, and reports/eda.md.

Why this exists: provides a single reproducible entrypoint that saves all
Stage 3 EDA artifacts under reports/ while leaving data/raw/ and data/processed/
completely untouched.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from src.config_utils import load_config, resolve_project_path
from src.eda_metrics import run_eda_metrics
from src.eda_plots import (
    plot_drugs_with_few_partners,
    plot_indian_ingredient_coverage,
    plot_partners_long_tail,
    plot_pubchem_coverage,
    plot_severity_distribution,
    plot_pairs_by_source_file,
)


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    """Write rows to a UTF-8 CSV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _format_eda_markdown(results: dict[str, Any]) -> str:
    """Render reports/eda.md strictly from computed Stage 3 statistics."""
    p_stats = results["partners"]["stats"]
    few = results["partners"]["few_partner_thresholds"]
    sev = results["severity"]
    src = results["source_files"]
    ind = results["indian_coverage"]["summary"]
    top_unmatched = results["indian_coverage"]["top_unmatched"][:15]
    pub = results["pubchem_coverage"]
    pair_cov = pub["pair_pre_rdkit_coverage"]

    lines: list[str] = [
        "# InterCheck — Stage 3 Exploratory Data Analysis (EDA)",
        "",
        "> **Disclaimer:** Research prototype, not medical advice. "
        "`\"No record found\"` or `\"no interaction predicted\"` NEVER means a combination is safe. "
        "An interaction here means a pair that may need medical attention.",
        "",
        "## 1. Partners per Drug (Long-Tail Degree Distribution)",
        "",
        f"- **DDInter drugs:** {p_stats['n_drugs']:,} unique drug IDs, "
        f"{p_stats['sum_degrees']:,} total drug-partner endpoints "
        f"({sev['total_pairs']:,} unique unordered pairs).",
        f"- **Degree distribution:** min = {p_stats['min']}, "
        f"P25 = {p_stats['p25']:.0f}, **median = {p_stats['median']:.0f}**, "
        f"mean = {p_stats['mean']:.2f} (SD = {p_stats['std']:.2f}), "
        f"P75 = {p_stats['p75']:.0f}, P90 = {p_stats['p90']:.0f}, "
        f"P95 = {p_stats['p95']:.0f}, max = {p_stats['max']:,}.",
        f"- **Hub concentration:** The top 10% highest-degree drugs "
        f"({p_stats['top_10pct_drugs_count']} drugs) account for "
        f"**{p_stats['top_10pct_degree_share_pct']:.2f}%** of all partner connections.",
        "",
        "![Partners per drug long tail](eda/figures/partners_long_tail.png)",
        "",
        "Top 10 highest-degree drugs (full top 25 in [top_degree_drugs.csv](eda/tables/top_degree_drugs.csv)):",
        "",
        "| Rank | Drug ID | Name | Partners |",
        "|---:|---|---|---:|",
    ]
    for row in results["partners"]["top_drugs"][:10]:
        lines.append(f"| {row['rank']} | {row['drug_id']} | {row['name']} | {row['n_partners']:,} |")

    lines.extend([
        "",
        "## 2. Severity Distribution",
        "",
        f"- **Total unique pairs:** {sev['total_pairs']:,}",
        f"- **Known-severity pairs (excluding `Unknown`):** {sev['known_severity_pairs']:,} "
        f"({100.0 * sev['known_severity_pairs'] / sev['total_pairs']:.2f}%)",
        f"- **Binary target balance (Major vs Moderate+Minor among known-severity pairs):** "
        f"{sev['binary_major_count']:,} Major (**{sev['binary_major_rate_pct']:.2f}%**) vs "
        f"{sev['binary_moderate_plus_minor_count']:,} Moderate+Minor "
        f"({100.0 - sev['binary_major_rate_pct']:.2f}%).",
        "",
        "| Severity | Pairs | % of All Pairs | % of Known Severity |",
        "|---|---:|---:|---:|",
    ])
    for row in sev["rows"]:
        known_pct = f"{row['pct_known_pairs']:.2f}%" if row["pct_known_pairs"] is not None else "—"
        lines.append(
            f"| {row['severity']} | {row['n_pairs']:,} | {row['pct_all_pairs']:.2f}% | {known_pct} |"
        )

    lines.extend([
        "",
        "![Severity distribution](eda/figures/severity_distribution.png)",
        "",
        "## 3. Pairs by Source File (`ddinter_downloads_code_*.csv`)",
        "",
        f"- **Unique pairs:** {src['total_unique_pairs']:,}; sum of per-file memberships: "
        f"{src['sum_file_memberships']:,} (pairs frequently appear across multiple ATC-letter files).",
        "",
        "| Source File | Pairs Present | Exclusive | Shared | % of Unique Pairs | Major | Moderate | Minor | Unknown |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for row in src["per_file_rows"]:
        lines.append(
            f"| {row['source_file']} | {row['total_pairs_present']:,} | {row['exclusive_pairs']:,} | "
            f"{row['shared_pairs']:,} | {row['pct_of_unique_pairs']:.2f}% | "
            f"{row['Major']:,} | {row['Moderate']:,} | {row['Minor']:,} | {row['Unknown']:,} |"
        )

    lines.extend([
        "",
        "Multi-file overlap breakdown (full combinations in [source_file_combinations.csv](eda/tables/source_file_combinations.csv)):",
        "",
        "| Source Files Containing Pair | Unique Pairs | % of Pairs |",
        "|---:|---:|---:|",
    ])
    for row in src["multiplicity_rows"]:
        lines.append(f"| {row['n_source_files']} | {row['n_pairs']:,} | {row['pct_pairs']:.2f}% |")

    lines.extend([
        "",
        "![Pairs by source file](eda/figures/pairs_by_source_file.png)",
        "",
        "## 4. Drugs with Few Partners",
        "",
        f"- **Drugs with exactly 1 partner:** {few['eq_1']} ({100.0 * few['eq_1'] / p_stats['n_drugs']:.2f}%)",
        f"- **Drugs with <= 2 partners:** {few['le_2']} ({100.0 * few['le_2'] / p_stats['n_drugs']:.2f}%)",
        f"- **Drugs with <= 5 partners:** {few['le_5']} ({100.0 * few['le_5'] / p_stats['n_drugs']:.2f}%)",
        f"- **Drugs with <= 10 partners:** {few['le_10']} ({100.0 * few['le_10'] / p_stats['n_drugs']:.2f}%)",
        f"- **Drugs with <= 20 partners:** {few['le_20']} ({100.0 * few['le_20'] / p_stats['n_drugs']:.2f}%)",
        "",
        "Full list of drugs with <= 5 partners is saved in [drugs_few_partners_le5.csv](eda/tables/drugs_few_partners_le5.csv).",
        "",
        "![Drugs with few partners](eda/figures/drugs_few_partners.png)",
        "",
        "## 5. Indian Ingredient Match Coverage",
        "",
        f"- **Unique ingredient names:** {ind['matched_ingredients']:,}/{ind['total_unique_ingredients']:,} "
        f"matched to DDInter (**{ind['matched_names_pct']:.2f}%**); "
        f"{ind['unmatched_ingredients']:,} unmatched ({100.0 - ind['matched_names_pct']:.2f}%).",
        f"- **Product-ingredient mentions:** {ind['matched_product_mentions']:,}/{ind['total_product_mentions']:,} "
        f"covered (**{ind['matched_mentions_pct']:.2f}%**); "
        f"{ind['unmatched_product_mentions']:,} unmatched ({100.0 - ind['matched_mentions_pct']:.2f}%).",
        f"- **Structure availability for unmatched Indian ingredients:** {ind['unmatched_with_pubchem_ok']:,}/"
        f"{ind['unmatched_ingredients']:,} unmatched ingredient names have `ok` SMILES in `pubchem_indian.csv`, "
        f"accounting for {ind['unmatched_mentions_with_pubchem_ok']:,}/{ind['unmatched_product_mentions']:,} "
        f"unmatched mentions (**{ind['unmatched_mentions_pubchem_ok_pct_of_unmatched']:.2f}%**). "
        "This highlights both brand-normalization opportunities (Stage 11) and cold-start structure prediction value.",
        "",
        "Top 15 unmatched Indian ingredients by product count (top 50 in [top_unmatched_indian_ingredients.csv](eda/tables/top_unmatched_indian_ingredients.csv)):",
        "",
        "| Rank | Ingredient | Normalized Name | Products | % All Mentions | PubChem Status |",
        "|---:|---|---|---:|---:|---|",
    ])
    for idx, row in enumerate(top_unmatched, start=1):
        lines.append(
            f"| {idx} | {row['ingredient']} | {row['ingredient_norm']} | "
            f"{row['n_products']:,} | {row['pct_all_mentions']:.2f}% | {row['pubchem_status']} |"
        )

    lines.extend([
        "",
        "![Indian ingredient coverage](eda/figures/indian_ingredient_coverage.png)",
        "",
        "## 6. PubChem Coverage",
        "",
        "| Dataset | Total | `ok` (SMILES) | `not_found` | Other (`failed`) | `ok` % |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for row in pub["tables"]:
        lines.append(
            f"| {row['dataset']} | {row['total']:,} | {row['ok']:,} | {row['not_found']:,} | "
            f"{row['other']:,} | {row['ok_pct']:.2f}% |"
        )

    lines.extend([
        "",
        f"- **Pre-RDKit pair coverage (both drugs `ok` in PubChem):** "
        f"{pair_cov['all_pairs_both_pubchem_ok']:,}/{pair_cov['all_pairs_total']:,} all pairs "
        f"(**{pair_cov['all_pairs_both_pubchem_ok_pct']:.2f}%**); "
        f"{pair_cov['known_severity_pairs_both_pubchem_ok']:,}/{pair_cov['known_severity_pairs_total']:,} "
        f"known-severity pairs (**{pair_cov['known_severity_pairs_both_pubchem_ok_pct']:.2f}%**).",
        "- Top DDInter drugs without PubChem SMILES (commonly biologics, vaccines, or mixtures; "
        "full top 30 in [top_ddinter_no_pubchem_smiles.csv](eda/tables/top_ddinter_no_pubchem_smiles.csv)) "
        "will be standardized and filtered in Stage 4.",
        "",
        "![PubChem coverage](eda/figures/pubchem_coverage.png)",
        "",
        "## Notes on Environment & Next Stage",
        "",
        "- Stage 3 EDA was executed using Python's standard library `csv`, `NumPy`, and `Matplotlib` "
        "(because `pandas` and `rdkit` DLLs are currently blocked by Windows Application Control in `.venv312`).",
        "- Stage 4 (RDKit SMILES standardization, salt removal, and structure filtering) will require an "
        "environment where RDKit can load (e.g., WSL2 or Linux Docker container).",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    """Run all Stage 3 EDA computations, save tables/plots/JSON, and write reports/eda.md."""
    config = load_config()
    reports_dir = resolve_project_path(config["paths"]["reports"])
    tables_dir = reports_dir / "eda" / "tables"
    figures_dir = reports_dir / "eda" / "figures"
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    results = run_eda_metrics()

    # 1. Save CSV tables
    _write_csv(
        tables_dir / "partners_degree_buckets.csv",
        ["partner_bucket", "n_drugs", "pct_drugs"],
        results["partners"]["buckets"],
    )
    _write_csv(
        tables_dir / "top_degree_drugs.csv",
        ["rank", "drug_id", "name", "n_partners", "name_norm"],
        results["partners"]["top_drugs"],
    )
    _write_csv(
        tables_dir / "drugs_few_partners_le5.csv",
        ["drug_id", "name", "n_partners", "name_norm", "lookup_name"],
        results["partners"]["low_degree_drugs"],
    )
    _write_csv(
        tables_dir / "severity_distribution.csv",
        ["severity", "n_pairs", "pct_all_pairs", "pct_known_pairs"],
        results["severity"]["rows"],
    )
    _write_csv(
        tables_dir / "pairs_by_source_file.csv",
        [
            "source_file", "total_pairs_present", "exclusive_pairs", "shared_pairs",
            "pct_of_unique_pairs", "Major", "Moderate", "Minor", "Unknown",
        ],
        results["source_files"]["per_file_rows"],
    )
    _write_csv(
        tables_dir / "source_file_combinations.csv",
        ["source_files", "n_pairs", "pct_pairs"],
        results["source_files"]["top_combinations"],
    )
    _write_csv(
        tables_dir / "top_unmatched_indian_ingredients.csv",
        ["ingredient", "ingredient_norm", "n_products", "pct_all_mentions", "pubchem_status"],
        results["indian_coverage"]["top_unmatched"],
    )
    _write_csv(
        tables_dir / "pubchem_coverage.csv",
        ["dataset", "total", "ok", "not_found", "other", "other_breakdown", "ok_pct", "not_found_pct"],
        results["pubchem_coverage"]["tables"],
    )
    _write_csv(
        tables_dir / "top_ddinter_no_pubchem_smiles.csv",
        ["drug_id", "name", "lookup_name", "n_partners", "pubchem_status"],
        results["pubchem_coverage"]["top_ddinter_no_pubchem_smiles"],
    )

    # 2. Save plots
    plot_partners_long_tail(
        results["partners"]["degrees"],
        results["partners"]["stats"],
        figures_dir / "partners_long_tail.png",
    )
    plot_severity_distribution(
        results["severity"],
        figures_dir / "severity_distribution.png",
    )
    plot_pairs_by_source_file(
        results["source_files"],
        figures_dir / "pairs_by_source_file.png",
    )
    plot_drugs_with_few_partners(
        results["partners"]["buckets"],
        figures_dir / "drugs_few_partners.png",
    )
    plot_indian_ingredient_coverage(
        results["indian_coverage"],
        figures_dir / "indian_ingredient_coverage.png",
    )
    plot_pubchem_coverage(
        results["pubchem_coverage"],
        figures_dir / "pubchem_coverage.png",
    )

    # 3. Save JSON summary (exclude raw numpy array)
    json_payload = {
        "stage": "Stage 3 - EDA",
        "seeds": results["seeds"],
        "partners": {
            k: v for k, v in results["partners"].items() if k != "degrees"
        },
        "severity": results["severity"],
        "source_files": results["source_files"],
        "indian_coverage": results["indian_coverage"],
        "pubchem_coverage": results["pubchem_coverage"],
    }
    json_path = reports_dir / "eda_summary.json"
    json_path.write_text(json.dumps(json_payload, indent=2), encoding="utf-8")

    # 4. Write reports/eda.md
    eda_md_path = reports_dir / "eda.md"
    eda_md_path.write_text(_format_eda_markdown(results), encoding="utf-8")

    print(f"Stage 3 EDA complete.")
    print(f"  Tables:  {tables_dir}")
    print(f"  Figures: {figures_dir}")
    print(f"  JSON:    {json_path}")
    print(f"  Report:  {eda_md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
