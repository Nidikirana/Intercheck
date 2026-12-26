"""Stage 3 exploratory data analysis (EDA) computations for InterCheck.

Why this exists: computes reproducible summary statistics and tabular outputs
from data/processed/ using only Python's standard library and NumPy (avoiding
pandas, which is blocked by Windows Application Control in this environment).
All inputs are opened read-only.
"""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from src.config_utils import load_config, resolve_project_path


def _read_csv(path: Path) -> list[dict[str, str]]:
    """Read a UTF-8-SIG CSV file as a list of row dicts."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def compute_partner_distribution(drugs_rows: list[dict[str, str]]) -> dict[str, Any]:
    """Compute long-tail summary statistics and buckets for partners per drug."""
    degrees = np.array([int(row["n_partners"]) for row in drugs_rows], dtype=np.int64)
    sorted_drugs = sorted(
        drugs_rows,
        key=lambda r: (-int(r["n_partners"]), r["drug_id"]),
    )

    total_degree_sum = int(degrees.sum())
    n_drugs = len(degrees)
    top_10pct_n = max(1, int(np.ceil(0.10 * n_drugs)))
    top_10pct_share = (
        100.0 * sum(int(r["n_partners"]) for r in sorted_drugs[:top_10pct_n]) / total_degree_sum
        if total_degree_sum
        else 0.0
    )

    # Bucket counts help motivate cold-start splits (many drugs have very few partners).
    buckets = [
        ("1", int(np.sum(degrees == 1))),
        ("2-5", int(np.sum((degrees >= 2) & (degrees <= 5)))),
        ("6-10", int(np.sum((degrees >= 6) & (degrees <= 10)))),
        ("11-20", int(np.sum((degrees >= 11) & (degrees <= 20)))),
        ("21-50", int(np.sum((degrees >= 21) & (degrees <= 50)))),
        ("51-100", int(np.sum((degrees >= 51) & (degrees <= 100)))),
        ("101-300", int(np.sum((degrees >= 101) & (degrees <= 300)))),
        (">300", int(np.sum(degrees > 300))),
    ]
    bucket_rows = [
        {
            "partner_bucket": label,
            "n_drugs": count,
            "pct_drugs": round(100.0 * count / n_drugs, 2) if n_drugs else 0.0,
        }
        for label, count in buckets
    ]

    few_partner_thresholds = {
        "eq_1": int(np.sum(degrees == 1)),
        "le_2": int(np.sum(degrees <= 2)),
        "le_5": int(np.sum(degrees <= 5)),
        "le_10": int(np.sum(degrees <= 10)),
        "le_20": int(np.sum(degrees <= 20)),
        "gt_20": int(np.sum(degrees > 20)),
    }

    low_degree_drugs = sorted(
        [
            {
                "drug_id": r["drug_id"],
                "name": r["name"],
                "n_partners": int(r["n_partners"]),
                "name_norm": r["name_norm"],
                "lookup_name": r["lookup_name"],
            }
            for r in drugs_rows
            if int(r["n_partners"]) <= 5
        ],
        key=lambda r: (r["n_partners"], r["name"].lower(), r["drug_id"]),
    )

    top_drugs = [
        {
            "rank": idx,
            "drug_id": r["drug_id"],
            "name": r["name"],
            "n_partners": int(r["n_partners"]),
            "name_norm": r["name_norm"],
        }
        for idx, r in enumerate(sorted_drugs[:25], start=1)
    ]

    stats = {
        "n_drugs": n_drugs,
        "sum_degrees": total_degree_sum,
        "min": int(degrees.min()) if n_drugs else 0,
        "p10": float(np.percentile(degrees, 10)) if n_drugs else 0.0,
        "p25": float(np.percentile(degrees, 25)) if n_drugs else 0.0,
        "median": float(np.median(degrees)) if n_drugs else 0.0,
        "mean": round(float(np.mean(degrees)), 2) if n_drugs else 0.0,
        "std": round(float(np.std(degrees)), 2) if n_drugs else 0.0,
        "p75": float(np.percentile(degrees, 75)) if n_drugs else 0.0,
        "p90": float(np.percentile(degrees, 90)) if n_drugs else 0.0,
        "p95": float(np.percentile(degrees, 95)) if n_drugs else 0.0,
        "p99": float(np.percentile(degrees, 99)) if n_drugs else 0.0,
        "max": int(degrees.max()) if n_drugs else 0,
        "top_10pct_drugs_count": top_10pct_n,
        "top_10pct_degree_share_pct": round(top_10pct_share, 2),
    }

    return {
        "stats": stats,
        "degrees": degrees,
        "buckets": bucket_rows,
        "few_partner_thresholds": few_partner_thresholds,
        "low_degree_drugs": low_degree_drugs,
        "top_drugs": top_drugs,
    }


def compute_severity_distribution(pairs_rows: list[dict[str, str]]) -> dict[str, Any]:
    """Compute severity counts across all pairs and known-severity pairs."""
    total = len(pairs_rows)
    counts = Counter(row["Level"] for row in pairs_rows)
    order = ["Major", "Moderate", "Minor", "Unknown"]
    known_total = total - counts.get("Unknown", 0)

    rows = []
    for level in order:
        cnt = counts.get(level, 0)
        rows.append({
            "severity": level,
            "n_pairs": cnt,
            "pct_all_pairs": round(100.0 * cnt / total, 2) if total else 0.0,
            "pct_known_pairs": (
                round(100.0 * cnt / known_total, 2)
                if (level != "Unknown" and known_total)
                else None
            ),
        })

    major_cnt = counts.get("Major", 0)
    mod_minor_cnt = counts.get("Moderate", 0) + counts.get("Minor", 0)
    return {
        "total_pairs": total,
        "known_severity_pairs": known_total,
        "excluded_unknown_pairs": counts.get("Unknown", 0),
        "binary_major_count": major_cnt,
        "binary_moderate_plus_minor_count": mod_minor_cnt,
        "binary_major_rate_pct": (
            round(100.0 * major_cnt / known_total, 2) if known_total else 0.0
        ),
        "rows": rows,
    }


def compute_source_file_distribution(pairs_rows: list[dict[str, str]]) -> dict[str, Any]:
    """Summarize pair counts by DDInter source file code and multi-file overlap."""
    total_pairs = len(pairs_rows)
    letter_counts: Counter[str] = Counter()
    exclusive_counts: Counter[str] = Counter()
    letter_severity: dict[str, Counter[str]] = defaultdict(Counter)
    multiplicity_counts: Counter[int] = Counter()
    combo_counts: Counter[str] = Counter()

    for row in pairs_rows:
        src = (row.get("source_files") or "").strip()
        level = row["Level"]
        combo_counts[src] += 1
        multiplicity_counts[len(src)] += 1
        if len(src) == 1:
            exclusive_counts[src] += 1
        for ch in src:
            letter_counts[ch] += 1
            letter_severity[ch][level] += 1

    per_file_rows = []
    for code in sorted(letter_counts):
        total_in_file = letter_counts[code]
        exclusive = exclusive_counts[code]
        shared = total_in_file - exclusive
        sev = letter_severity[code]
        per_file_rows.append({
            "source_file": code,
            "total_pairs_present": total_in_file,
            "exclusive_pairs": exclusive,
            "shared_pairs": shared,
            "pct_of_unique_pairs": round(100.0 * total_in_file / total_pairs, 2) if total_pairs else 0.0,
            "Major": sev.get("Major", 0),
            "Moderate": sev.get("Moderate", 0),
            "Minor": sev.get("Minor", 0),
            "Unknown": sev.get("Unknown", 0),
        })

    multiplicity_rows = [
        {
            "n_source_files": n_files,
            "n_pairs": cnt,
            "pct_pairs": round(100.0 * cnt / total_pairs, 2) if total_pairs else 0.0,
        }
        for n_files, cnt in sorted(multiplicity_counts.items())
    ]

    top_combos = [
        {
            "source_files": combo,
            "n_pairs": cnt,
            "pct_pairs": round(100.0 * cnt / total_pairs, 2) if total_pairs else 0.0,
        }
        for combo, cnt in combo_counts.most_common(15)
    ]

    return {
        "total_unique_pairs": total_pairs,
        "sum_file_memberships": sum(letter_counts.values()),
        "per_file_rows": per_file_rows,
        "multiplicity_rows": multiplicity_rows,
        "top_combinations": top_combos,
    }


def compute_indian_coverage(
    match_rows: list[dict[str, str]],
    pubchem_indian_rows: list[dict[str, str]],
) -> dict[str, Any]:
    """Compute Indian ingredient DDInter match coverage and top unmatched items."""
    pubchem_by_name = {row["name"]: row for row in pubchem_indian_rows}

    total_names = len(match_rows)
    matched_names = 0
    unmatched_names = 0
    total_mentions = 0
    matched_mentions = 0
    unmatched_with_pubchem_ok = 0
    unmatched_mentions_with_pubchem_ok = 0

    unmatched_rows = []
    for row in match_rows:
        n_prod = int(row["n_products"])
        total_mentions += n_prod
        ddinter_id = (row.get("ddinter_id") or "").strip()
        pub_status = pubchem_by_name.get(row["ingredient"], {}).get("status", "missing")
        if ddinter_id:
            matched_names += 1
            matched_mentions += n_prod
        else:
            unmatched_names += 1
            if pub_status == "ok":
                unmatched_with_pubchem_ok += 1
                unmatched_mentions_with_pubchem_ok += n_prod
            unmatched_rows.append({
                "ingredient": row["ingredient"],
                "ingredient_norm": row["ingredient_norm"],
                "n_products": n_prod,
                "pct_all_mentions": 0.0,
                "pubchem_status": pub_status,
            })

    for item in unmatched_rows:
        item["pct_all_mentions"] = (
            round(100.0 * item["n_products"] / total_mentions, 3) if total_mentions else 0.0
        )

    unmatched_rows.sort(key=lambda r: (-r["n_products"], r["ingredient"]))
    unmatched_mentions = total_mentions - matched_mentions

    return {
        "summary": {
            "total_unique_ingredients": total_names,
            "matched_ingredients": matched_names,
            "unmatched_ingredients": unmatched_names,
            "matched_names_pct": round(100.0 * matched_names / total_names, 2) if total_names else 0.0,
            "total_product_mentions": total_mentions,
            "matched_product_mentions": matched_mentions,
            "unmatched_product_mentions": unmatched_mentions,
            "matched_mentions_pct": (
                round(100.0 * matched_mentions / total_mentions, 2) if total_mentions else 0.0
            ),
            "unmatched_with_pubchem_ok": unmatched_with_pubchem_ok,
            "unmatched_mentions_with_pubchem_ok": unmatched_mentions_with_pubchem_ok,
            "unmatched_mentions_pubchem_ok_pct_of_unmatched": (
                round(100.0 * unmatched_mentions_with_pubchem_ok / unmatched_mentions, 2)
                if unmatched_mentions
                else 0.0
            ),
        },
        "top_unmatched": unmatched_rows[:50],
    }


def compute_pubchem_coverage(
    drugs_rows: list[dict[str, str]],
    pairs_rows: list[dict[str, str]],
    pubchem_ddinter_rows: list[dict[str, str]],
    pubchem_indian_rows: list[dict[str, str]],
) -> dict[str, Any]:
    """Summarize PubChem status across lookup tables, DDInter drugs, and pairs."""
    def summarize_lookup(rows: list[dict[str, str]], label: str) -> dict[str, Any]:
        counts = Counter(row.get("status", "") for row in rows)
        total = len(rows)
        ok = counts.get("ok", 0)
        not_found = counts.get("not_found", 0)
        other = total - ok - not_found
        return {
            "dataset": label,
            "total": total,
            "ok": ok,
            "not_found": not_found,
            "other": other,
            "other_breakdown": {
                k: v for k, v in sorted(counts.items()) if k not in ("ok", "not_found")
            },
            "ok_pct": round(100.0 * ok / total, 2) if total else 0.0,
            "not_found_pct": round(100.0 * not_found / total, 2) if total else 0.0,
        }

    ddinter_lookup_summary = summarize_lookup(pubchem_ddinter_rows, "pubchem_ddinter_lookup")
    indian_lookup_summary = summarize_lookup(pubchem_indian_rows, "pubchem_indian_lookup")

    # Join lookup status back to all 1,939 DDInter drug IDs via lookup_name.
    pub_by_lookup = {row["name"]: row for row in pubchem_ddinter_rows}
    drug_status_counts: Counter[str] = Counter()
    drug_has_smiles: dict[str, bool] = {}
    unmapped_drug_examples: list[dict[str, Any]] = []

    for drug in drugs_rows:
        pub = pub_by_lookup.get(drug["lookup_name"])
        status = pub["status"] if pub else "missing_lookup"
        has_smiles = bool(pub and status == "ok" and (pub.get("smiles") or "").strip())
        drug_status_counts[status] += 1
        drug_has_smiles[drug["drug_id"]] = has_smiles
        if not has_smiles:
            unmapped_drug_examples.append({
                "drug_id": drug["drug_id"],
                "name": drug["name"],
                "lookup_name": drug["lookup_name"],
                "n_partners": int(drug["n_partners"]),
                "pubchem_status": status,
            })

    unmapped_drug_examples.sort(key=lambda r: (-r["n_partners"], r["name"].lower()))

    n_drugs = len(drugs_rows)
    drugs_ok = drug_status_counts.get("ok", 0)
    drugs_not_found = drug_status_counts.get("not_found", 0)
    drugs_other = n_drugs - drugs_ok - drugs_not_found

    ddinter_drug_summary = {
        "dataset": "ddinter_drugs_joined",
        "total": n_drugs,
        "ok": drugs_ok,
        "not_found": drugs_not_found,
        "other": drugs_other,
        "other_breakdown": {
            k: v for k, v in sorted(drug_status_counts.items()) if k not in ("ok", "not_found")
        },
        "ok_pct": round(100.0 * drugs_ok / n_drugs, 2) if n_drugs else 0.0,
        "not_found_pct": round(100.0 * drugs_not_found / n_drugs, 2) if n_drugs else 0.0,
    }

    # Check how many pairs have PubChem SMILES on both sides (before Stage 4 RDKit cleaning).
    all_both_ok = 0
    known_total = 0
    known_both_ok = 0
    for pair in pairs_rows:
        both_ok = (
            drug_has_smiles.get(pair["DDInterID_A"], False)
            and drug_has_smiles.get(pair["DDInterID_B"], False)
        )
        if both_ok:
            all_both_ok += 1
        if pair["Level"] != "Unknown":
            known_total += 1
            if both_ok:
                known_both_ok += 1

    return {
        "tables": [ddinter_lookup_summary, ddinter_drug_summary, indian_lookup_summary],
        "pair_pre_rdkit_coverage": {
            "all_pairs_total": len(pairs_rows),
            "all_pairs_both_pubchem_ok": all_both_ok,
            "all_pairs_both_pubchem_ok_pct": (
                round(100.0 * all_both_ok / len(pairs_rows), 2) if pairs_rows else 0.0
            ),
            "known_severity_pairs_total": known_total,
            "known_severity_pairs_both_pubchem_ok": known_both_ok,
            "known_severity_pairs_both_pubchem_ok_pct": (
                round(100.0 * known_both_ok / known_total, 2) if known_total else 0.0
            ),
        },
        "top_ddinter_no_pubchem_smiles": unmapped_drug_examples[:30],
    }


def run_eda_metrics(config_path: Path | None = None) -> dict[str, Any]:
    """Load processed datasets read-only and compute all Stage 3 EDA results."""
    config = load_config(config_path)
    paths_cfg = config["paths"]

    pairs_rows = _read_csv(resolve_project_path(paths_cfg["ddinter_pairs"]))
    drugs_rows = _read_csv(resolve_project_path(paths_cfg["ddinter_drugs"]))
    match_rows = _read_csv(resolve_project_path(paths_cfg["ingredient_match"]))
    pubchem_ddinter_rows = _read_csv(resolve_project_path(paths_cfg["pubchem_ddinter"]))
    pubchem_indian_rows = _read_csv(resolve_project_path(paths_cfg["pubchem_indian"]))

    partners = compute_partner_distribution(drugs_rows)
    severity = compute_severity_distribution(pairs_rows)
    source_files = compute_source_file_distribution(pairs_rows)
    indian = compute_indian_coverage(match_rows, pubchem_indian_rows)
    pubchem = compute_pubchem_coverage(
        drugs_rows, pairs_rows, pubchem_ddinter_rows, pubchem_indian_rows
    )

    return {
        "seeds": config.get("seeds", []),
        "partners": partners,
        "severity": severity,
        "source_files": source_files,
        "indian_coverage": indian,
        "pubchem_coverage": pubchem,
    }
