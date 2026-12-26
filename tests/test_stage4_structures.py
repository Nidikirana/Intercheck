"""Tests for Stage 4 partial structure table."""
from __future__ import annotations

import csv

from src.config_utils import load_config, resolve_project_path


def test_drugs_with_structure_schema_and_honesty() -> None:
    """Verify drugs_with_structure.csv preserves PubChem SMILES and never fabricates canonical SMILES."""
    config = load_config()
    struct_path = resolve_project_path(config["paths"]["drugs_with_structure"])
    pub_path = resolve_project_path(config["paths"]["pubchem_ddinter"])

    assert struct_path.is_file()
    with pub_path.open("r", encoding="utf-8-sig", newline="") as handle:
        pub_map = {r["name"]: r for r in csv.DictReader(handle)}

    with struct_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert len(rows) == 1939
    assert len({r["drug_id"] for r in rows}) == 1939

    pending_cnt = 0
    missing_cnt = 0
    for r in rows:
        # Must never fabricate RDKit canonical SMILES when RDKit is unavailable
        assert r["canonical_smiles"] == ""
        pub = pub_map[r["lookup_name"]]
        assert r["pubchem_smiles"] == (pub.get("smiles") or "").strip()
        if r["has_pubchem_smiles"] == "true":
            pending_cnt += 1
            assert r["standardisation_status"] == "pending_rdkit"
            assert r["excluded_from_structure_model"] == "false"
        else:
            missing_cnt += 1
            assert r["standardisation_status"] == "no_pubchem_structure"
            assert r["excluded_from_structure_model"] == "true"

    assert pending_cnt == 1652
    assert missing_cnt == 287
