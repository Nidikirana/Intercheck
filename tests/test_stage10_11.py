"""Verification tests for Stage 10 explainer helpers and Stage 11 brand mapping."""
from __future__ import annotations

import csv
import json

from src.brand_mapper import BrandResolver, norm_name
from src.config_utils import PROJECT_ROOT
from src.explain import smiles_jaccard


def test_norm_name_synonyms_and_salts() -> None:
    assert norm_name("Paracetamol (650mg)") == "acetaminophen"
    assert norm_name("Amoxycillin Trihydrate") == "amoxicillin"
    assert norm_name("Metformin Hydrochloride") == "metformin"


def test_smiles_jaccard_symmetric() -> None:
    s1 = "CC(=O)OC1=CC=CC=C1C(=O)O"
    s2 = "CC(C)CC1=CC=C(C=C1)C(C)C(=O)O"
    assert smiles_jaccard(s1, s2) == smiles_jaccard(s2, s1)
    assert smiles_jaccard(s1, s1) == 1.0


def test_brand_resolver_augmentin_and_hand_check_report() -> None:
    resolver = BrandResolver.from_config()
    resolved = resolver.resolve_medicine("Augmentin 625 Duo Tablet")
    names = [i["name"] for i in resolved["ingredients"]]
    assert "amoxicillin" in names
    assert "clavulanic acid" in names

    sheet_path = PROJECT_ROOT / "reports" / "brand_mapping_check_100.csv"
    summary_path = PROJECT_ROOT / "reports" / "stage11_brand_mapping.json"
    assert sheet_path.is_file()
    assert summary_path.is_file()
    with sheet_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 100
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["sample_size"] == 100
