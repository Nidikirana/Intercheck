"""Stage 4 (Partial): Join PubChem SMILES to DDInter drugs without RDKit.

Why this exists: RDKit is blocked by Windows Application Control in .venv312,
so full molecular standardisation (salt removal, largest-fragment selection,
RDKit canonical SMILES, and RDKit valence validation) cannot run safely on this
host. This module performs the valid pure-Python join, preserves raw PubChem
SMILES verbatim, flags multi-fragment SMILES, excludes drugs lacking PubChem
SMILES, and marks standardisation honestly as pending_rdkit.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from src.config_utils import load_config, resolve_project_path


def _read_csv(path: Path) -> list[dict[str, str]]:
    """Read a UTF-8-SIG CSV file as a list of row dicts."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def build_drugs_with_structure(config_path: Path | None = None) -> dict[str, Any]:
    """Join PubChem SMILES to DDInter drugs and save drugs_with_structure.csv."""
    config = load_config(config_path)
    paths_cfg = config["paths"]
    reports_dir = resolve_project_path(paths_cfg["reports"])
    reports_dir.mkdir(parents=True, exist_ok=True)

    drugs_rows = _read_csv(resolve_project_path(paths_cfg["ddinter_drugs"]))
    pubchem_rows = _read_csv(resolve_project_path(paths_cfg["pubchem_ddinter"]))
    pub_by_lookup = {row["name"]: row for row in pubchem_rows}

    out_rows: list[dict[str, Any]] = []
    status_counts: Counter[str] = Counter()
    pubchem_status_counts: Counter[str] = Counter()
    multi_fragment_drugs: list[dict[str, Any]] = []
    missing_structure_drugs: list[dict[str, Any]] = []

    for drug in drugs_rows:
        pub = pub_by_lookup.get(drug["lookup_name"], {})
        pub_status = pub.get("status", "missing_lookup")
        cid = (pub.get("cid") or "").strip()
        raw_smiles = (pub.get("smiles") or "").strip()
        has_pubchem_smiles = pub_status == "ok" and bool(raw_smiles)

        fragment_count = len(raw_smiles.split(".")) if has_pubchem_smiles else 0
        is_multi_fragment = fragment_count > 1

        if has_pubchem_smiles:
            std_status = "pending_rdkit"
            valid_flag = "pending_rdkit"
            excluded = "false"
        else:
            std_status = "no_pubchem_structure"
            valid_flag = "false"
            excluded = "true"

        status_counts[std_status] += 1
        pubchem_status_counts[pub_status] += 1

        row_out = {
            "drug_id": drug["drug_id"],
            "name": drug["name"],
            "name_norm": drug["name_norm"],
            "lookup_name": drug["lookup_name"],
            "n_partners": int(drug["n_partners"]),
            "pubchem_status": pub_status,
            "pubchem_cid": cid,
            "pubchem_smiles": raw_smiles,
            "canonical_smiles": "",
            "has_pubchem_smiles": "true" if has_pubchem_smiles else "false",
            "is_multi_fragment": "true" if is_multi_fragment else "false",
            "fragment_count": fragment_count,
            "standardisation_status": std_status,
            "has_valid_structure": valid_flag,
            "excluded_from_structure_model": excluded,
        }
        out_rows.append(row_out)

        if is_multi_fragment:
            multi_fragment_drugs.append({
                "drug_id": drug["drug_id"],
                "name": drug["name"],
                "n_partners": int(drug["n_partners"]),
                "fragment_count": fragment_count,
                "pubchem_smiles": raw_smiles,
            })
        if not has_pubchem_smiles:
            missing_structure_drugs.append({
                "drug_id": drug["drug_id"],
                "name": drug["name"],
                "lookup_name": drug["lookup_name"],
                "n_partners": int(drug["n_partners"]),
                "pubchem_status": pub_status,
            })

    out_csv_path = resolve_project_path(paths_cfg["drugs_with_structure"])
    out_csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "drug_id",
        "name",
        "name_norm",
        "lookup_name",
        "n_partners",
        "pubchem_status",
        "pubchem_cid",
        "pubchem_smiles",
        "canonical_smiles",
        "has_pubchem_smiles",
        "is_multi_fragment",
        "fragment_count",
        "standardisation_status",
        "has_valid_structure",
        "excluded_from_structure_model",
    ]
    with out_csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(out_rows)

    multi_fragment_drugs.sort(key=lambda r: (-r["n_partners"], r["name"].lower()))
    missing_structure_drugs.sort(key=lambda r: (-r["n_partners"], r["name"].lower()))

    summary = {
        "stage": "Stage 4 - Structures (Partial, RDKit Blocked)",
        "rdkit_available": False,
        "rdkit_block_reason": (
            "Windows Application Control blocks unsigned RDKit DLL (rdBase) in .venv312."
        ),
        "total_ddinter_drugs": len(out_rows),
        "with_pubchem_smiles": status_counts["pending_rdkit"],
        "without_pubchem_smiles": status_counts["no_pubchem_structure"],
        "multi_fragment_smiles_count": len(multi_fragment_drugs),
        "pubchem_status_counts": dict(pubchem_status_counts),
        "standardisation_status_counts": dict(status_counts),
        "output_csv": str(out_csv_path),
        "top_missing_structure_drugs": missing_structure_drugs[:25],
        "top_multi_fragment_drugs": multi_fragment_drugs[:25],
    }

    json_path = reports_dir / "stage4_structure_summary.json"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md_lines = [
        "# InterCheck — Stage 4 Structure Preparation Report (Partial)",
        "",
        "> **Environment Limitation:** RDKit is blocked by Windows Application Control "
        "(`rdBase` DLL block) in `.venv312`. This partial Stage 4 joins PubChem SMILES "
        "verbatim and marks chemical standardisation honestly as `pending_rdkit`.",
        "",
        "## Summary Counts",
        "",
        f"- **Total DDInter drugs:** {len(out_rows):,}",
        f"- **With PubChem SMILES (`standardisation_status = pending_rdkit`):** "
        f"{status_counts['pending_rdkit']:,} ({100.0 * status_counts['pending_rdkit'] / len(out_rows):.2f}%)",
        f"- **Excluded — no PubChem SMILES (`no_pubchem_structure`):** "
        f"{status_counts['no_pubchem_structure']:,} ({100.0 * status_counts['no_pubchem_structure'] / len(out_rows):.2f}%)",
        f"- **Multi-fragment PubChem SMILES (`.`, awaiting RDKit SaltRemover/LargestFragmentChooser):** "
        f"{len(multi_fragment_drugs):,}",
        "",
        "## Completed vs Blocked Requirements",
        "",
        "- **Completed:** Join PubChem SMILES to DDInter drugs; identify/exclude drugs without PubChem SMILES; flag multi-fragment SMILES; save `data/processed/drugs_with_structure.csv` with `canonical_smiles` left empty.",
        "- **Blocked (requires RDKit):** Salt removal, largest-fragment selection, RDKit sanitization/valence checks, and RDKit canonical SMILES generation.",
        "",
        "## Top Excluded Drugs (No PubChem SMILES, by DDInter Partners)",
        "",
        "| Drug ID | Name | Partners | PubChem Status |",
        "|---|---|---:|---|",
    ]
    for row in missing_structure_drugs[:15]:
        md_lines.append(
            f"| {row['drug_id']} | {row['name']} | {row['n_partners']:,} | {row['pubchem_status']} |"
        )

    md_path = reports_dir / "stage4_structure_report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    """Run partial Stage 4 structure preparation and print summary."""
    summary = build_drugs_with_structure()
    print(
        f"Stage 4 (Partial) complete: {summary['with_pubchem_smiles']:,} drugs pending_rdkit, "
        f"{summary['without_pubchem_smiles']:,} excluded (no_pubchem_structure), "
        f"{summary['multi_fragment_smiles_count']:,} multi-fragment SMILES flagged."
    )
    print(f"Saved: {summary['output_csv']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
