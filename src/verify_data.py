"""Stage 2 read-only verification of existing processed datasets.

Why this exists: confirms that the pre-generated files in data/processed/
match expected schemas, row counts, severity distributions, Indian ingredient
match coverage, and PubChem lookup coverage without altering or rerunning Phase 2.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from src.config_utils import load_config, resolve_project_path


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read a UTF-8-SIG CSV file and return (fieldnames, rows)."""
    if not path.exists():
        raise FileNotFoundError(f"Expected processed dataset not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    return fieldnames, rows


def verify_pubchem_table(path: Path, expected_columns: set[str]) -> dict[str, Any]:
    """Summarize status counts and SMILES availability for a PubChem CSV."""
    cols, rows = read_csv_rows(path)
    missing_cols = sorted(expected_columns - set(cols))
    status_counts = Counter(row.get("status", "") for row in rows)
    non_empty_smiles = sum(1 for row in rows if (row.get("smiles") or "").strip())
    ok_with_smiles = sum(
        1
        for row in rows
        if row.get("status") == "ok" and (row.get("smiles") or "").strip()
    )
    total = len(rows)
    ok_count = status_counts.get("ok", 0)
    not_found_count = status_counts.get("not_found", 0)
    return {
        "path": str(path),
        "columns": cols,
        "missing_columns": missing_cols,
        "total_rows": total,
        "status_counts": dict(status_counts),
        "ok_count": ok_count,
        "not_found_count": not_found_count,
        "other_status_count": total - ok_count - not_found_count,
        "ok_pct": round(100.0 * ok_count / total, 2) if total else 0.0,
        "non_empty_smiles": non_empty_smiles,
        "ok_with_smiles": ok_with_smiles,
    }


def main() -> int:
    """Verify all Stage 2 processed CSVs against AGENTS.md expectations."""
    config = load_config()
    paths_cfg = config["paths"]
    expected = config["expected_stage2_counts"]
    reports_dir = resolve_project_path(paths_cfg["reports"])
    reports_dir.mkdir(parents=True, exist_ok=True)

    pairs_path = resolve_project_path(paths_cfg["ddinter_pairs"])
    drugs_path = resolve_project_path(paths_cfg["ddinter_drugs"])
    indian_path = resolve_project_path(paths_cfg["indian_ingredients"])
    match_path = resolve_project_path(paths_cfg["ingredient_match"])
    pubchem_ddinter_path = resolve_project_path(paths_cfg["pubchem_ddinter"])
    pubchem_indian_path = resolve_project_path(paths_cfg["pubchem_indian"])

    # 1. ddinter_pairs.csv
    pairs_cols, pairs_rows = read_csv_rows(pairs_path)
    severity_counts = Counter(row["Level"] for row in pairs_rows)
    unique_pair_keys = len({row["pair_key"] for row in pairs_rows})

    # 2. ddinter_drugs.csv
    drugs_cols, drugs_rows = read_csv_rows(drugs_path)
    unique_drug_ids = len({row["drug_id"] for row in drugs_rows})

    # 3. indian_ingredients.csv & ingredient_match.csv
    indian_cols, indian_rows = read_csv_rows(indian_path)
    match_cols, match_rows = read_csv_rows(match_path)
    matched_rows = [row for row in match_rows if (row.get("ddinter_id") or "").strip()]
    total_mentions = sum(int(row["n_products"]) for row in match_rows)
    matched_mentions = sum(int(row["n_products"]) for row in matched_rows)
    mention_coverage_pct = (
        round(100.0 * matched_mentions / total_mentions, 2) if total_mentions else 0.0
    )

    # 4. PubChem lookups
    pubchem_ddinter_summary = verify_pubchem_table(
        pubchem_ddinter_path, {"name", "status", "cid", "smiles"}
    )
    pubchem_indian_summary = verify_pubchem_table(
        pubchem_indian_path, {"name", "status", "cid", "smiles"}
    )

    # 5. Check against AGENTS.md / README_FIRST.md counts
    checks = {
        "ddinter_pairs_count": {
            "actual": len(pairs_rows),
            "expected": expected["ddinter_pairs"],
            "matches": len(pairs_rows) == expected["ddinter_pairs"],
        },
        "ddinter_unique_pair_keys": {
            "actual": unique_pair_keys,
            "expected": expected["ddinter_pairs"],
            "matches": unique_pair_keys == expected["ddinter_pairs"],
        },
        "ddinter_drugs_count": {
            "actual": len(drugs_rows),
            "expected": expected["ddinter_drugs"],
            "matches": len(drugs_rows) == expected["ddinter_drugs"],
        },
        "ddinter_unique_drug_ids": {
            "actual": unique_drug_ids,
            "expected": expected["ddinter_drugs"],
            "matches": unique_drug_ids == expected["ddinter_drugs"],
        },
        "severity_counts": {
            "actual": dict(severity_counts),
            "expected": expected["severity_counts"],
            "matches": dict(severity_counts) == expected["severity_counts"],
        },
        "indian_ingredients_count": {
            "actual": len(indian_rows),
            "expected": expected["indian_ingredients"],
            "matches": len(indian_rows) == expected["indian_ingredients"],
        },
        "indian_ingredients_matched_count": {
            "actual": len(matched_rows),
            "expected": expected["indian_ingredients_matched"],
            "matches": len(matched_rows) == expected["indian_ingredients_matched"],
        },
    }

    all_counts_match = all(item["matches"] for item in checks.values())
    report = {
        "stage": "Stage 2 - Verify Processed Data",
        "all_expected_counts_match": all_counts_match,
        "schemas": {
            "ddinter_pairs": pairs_cols,
            "ddinter_drugs": drugs_cols,
            "indian_ingredients": indian_cols,
            "ingredient_match": match_cols,
        },
        "checks": checks,
        "indian_mention_coverage": {
            "matched_mentions": matched_mentions,
            "total_mentions": total_mentions,
            "coverage_pct": mention_coverage_pct,
        },
        "pubchem_ddinter": pubchem_ddinter_summary,
        "pubchem_indian": pubchem_indian_summary,
    }

    out_path = reports_dir / "stage2_data_verification.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("Stage 2 Processed Data Verification")
    print("=" * 72)
    print(f"ddinter_pairs.csv:      {len(pairs_rows):,} rows (expected {expected['ddinter_pairs']:,}) | match={checks['ddinter_pairs_count']['matches']}")
    print(f"  Severity counts:      {dict(severity_counts)} | match={checks['severity_counts']['matches']}")
    print(f"ddinter_drugs.csv:      {len(drugs_rows):,} rows (unique IDs={unique_drug_ids:,}, expected {expected['ddinter_drugs']:,}) | match={checks['ddinter_drugs_count']['matches']}")
    print(f"indian_ingredients.csv: {len(indian_rows):,} rows (expected {expected['indian_ingredients']:,}) | match={checks['indian_ingredients_count']['matches']}")
    print(
        f"ingredient_match.csv:   {len(matched_rows):,}/{len(match_rows):,} matched "
        f"(expected {expected['indian_ingredients_matched']:,}) | "
        f"{matched_mentions:,}/{total_mentions:,} product mentions ({mention_coverage_pct:.2f}%)"
    )
    print("-" * 72)
    print(
        f"pubchem_ddinter.csv:    total={pubchem_ddinter_summary['total_rows']:,} | "
        f"ok={pubchem_ddinter_summary['ok_count']:,} ({pubchem_ddinter_summary['ok_pct']}%) | "
        f"not_found={pubchem_ddinter_summary['not_found_count']:,} | "
        f"other={pubchem_ddinter_summary['other_status_count']:,} | "
        f"statuses={pubchem_ddinter_summary['status_counts']}"
    )
    print(
        f"pubchem_indian.csv:     total={pubchem_indian_summary['total_rows']:,} | "
        f"ok={pubchem_indian_summary['ok_count']:,} ({pubchem_indian_summary['ok_pct']}%) | "
        f"not_found={pubchem_indian_summary['not_found_count']:,} | "
        f"other={pubchem_indian_summary['other_status_count']:,} | "
        f"statuses={pubchem_indian_summary['status_counts']}"
    )
    print("=" * 72)
    print(f"All expected counts match: {all_counts_match}")
    print(f"Saved report: {out_path}")

    return 0 if all_counts_match else 1


if __name__ == "__main__":
    raise SystemExit(main())
