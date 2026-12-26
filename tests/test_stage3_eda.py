"""Verification tests for Stage 3 EDA outputs and wording rules."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from src.config_utils import PROJECT_ROOT, load_config, resolve_project_path


EXPECTED_TABLES = [
    "partners_degree_buckets.csv",
    "top_degree_drugs.csv",
    "drugs_few_partners_le5.csv",
    "severity_distribution.csv",
    "pairs_by_source_file.csv",
    "source_file_combinations.csv",
    "top_unmatched_indian_ingredients.csv",
    "pubchem_coverage.csv",
    "top_ddinter_no_pubchem_smiles.csv",
]

EXPECTED_FIGURES = [
    "partners_long_tail.png",
    "severity_distribution.png",
    "pairs_by_source_file.png",
    "drugs_few_partners.png",
    "indian_ingredient_coverage.png",
    "pubchem_coverage.png",
]


def test_stage3_files_exist_and_nonempty() -> None:
    """All Stage 3 tables, PNG figures, JSON summary, and eda.md must exist."""
    config = load_config()
    reports_dir = resolve_project_path(config["paths"]["reports"])
    tables_dir = reports_dir / "eda" / "tables"
    figures_dir = reports_dir / "eda" / "figures"

    assert (reports_dir / "eda.md").is_file()
    assert (reports_dir / "eda.md").stat().st_size > 500
    assert (reports_dir / "eda_summary.json").is_file()

    for name in EXPECTED_TABLES:
        path = tables_dir / name
        assert path.is_file(), f"Missing table: {path}"
        with path.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        assert len(rows) > 0, f"Empty table: {path}"

    for name in EXPECTED_FIGURES:
        path = figures_dir / name
        assert path.is_file(), f"Missing figure: {path}"
        raw = path.read_bytes()
        assert len(raw) > 5000, f"Suspiciously small PNG: {path}"
        assert raw.startswith(b"\x89PNG\r\n\x1a\n"), f"Invalid PNG header: {path}"


def test_stage3_summary_matches_stage2_counts() -> None:
    """EDA summary counts must remain consistent with Stage 2 verified counts."""
    config = load_config()
    reports_dir = resolve_project_path(config["paths"]["reports"])
    summary = json.loads((reports_dir / "eda_summary.json").read_text(encoding="utf-8"))

    assert summary["partners"]["stats"]["n_drugs"] == 1939
    assert summary["severity"]["total_pairs"] == 160235
    assert summary["severity"]["known_severity_pairs"] == 130422
    assert summary["severity"]["excluded_unknown_pairs"] == 29813
    assert summary["severity"]["binary_major_count"] == 26914
    assert summary["source_files"]["total_unique_pairs"] == 160235
    assert summary["indian_coverage"]["summary"]["total_unique_ingredients"] == 1721
    assert summary["indian_coverage"]["summary"]["matched_ingredients"] == 952

    # Sum of partner buckets must equal total DDInter drugs
    bucket_sum = sum(row["n_drugs"] for row in summary["partners"]["buckets"])
    assert bucket_sum == 1939


def test_eda_markdown_respects_agents_wording() -> None:
    """eda.md must include the prototype disclaimer and avoid forbidden words."""
    eda_md = (PROJECT_ROOT / "reports" / "eda.md").read_text(encoding="utf-8")
    lower = eda_md.lower()
    assert "research prototype, not medical advice" in lower
    assert "never means a combination is safe" in lower
    assert re.search(r"\bdangerous\b", lower) is None
    assert re.search(r"\bbad\b", lower) is None
