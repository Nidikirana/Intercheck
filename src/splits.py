"""Stage 5: Severity target construction and leak-free drug-wise S0/S1/S2 splits.

Why this exists: builds the severity modeling dataset (excluding Unknown severity
and drugs lacking PubChem SMILES) and creates deterministic drug-wise splits
for each configured seed so S0 (both seen), S1 (one unseen), and S2 (both unseen)
evaluate cold-start generalization without drug leakage.

Note on near-duplicate control: removing test drugs with Tanimoto > 0.85
requires RDKit Morgan fingerprints (blocked by Windows Application Control).
This module preserves the unfiltered splits and marks near-duplicate filtering
honestly as blocked_rdkit.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from src.config_utils import load_config, resolve_project_path

LEVEL_TO_CLASS = {"Minor": 0, "Moderate": 1, "Major": 2}
CLASS_TO_LEVEL = {0: "Minor", 1: "Moderate", 2: "Major"}


@dataclass(frozen=True)
class SeverityPair:
    """One labeled DDInter pair where both drugs have PubChem SMILES."""

    pair_key: str
    drug_a: str
    drug_b: str
    level: str
    y_binary: int
    y_multiclass: int


@dataclass
class DrugWiseSplit:
    """Container for one seed's leak-free drug-wise split."""

    seed: int
    train_drugs: set[str]
    val_drugs: set[str]
    test_drugs: set[str]
    train_seen_drugs: set[str]
    train: list[SeverityPair]
    val_s0: list[SeverityPair]
    val_s1: list[SeverityPair]
    val_s2: list[SeverityPair]
    test_s0: list[SeverityPair]
    test_s1: list[SeverityPair]
    test_s2: list[SeverityPair]
    near_duplicate_filter_status: str = "blocked_rdkit"


def load_eligible_drugs_and_pairs(
    config_path: Path | None = None,
) -> tuple[dict[str, dict[str, str]], list[SeverityPair]]:
    """Load drugs with PubChem SMILES and known-severity pairs between them."""
    config = load_config(config_path)
    paths_cfg = config["paths"]
    allowed_levels = set(config["targets"]["severity_levels"])

    drugs_path = resolve_project_path(paths_cfg["drugs_with_structure"])
    with drugs_path.open("r", encoding="utf-8", newline="") as handle:
        drug_records = {
            row["drug_id"]: row
            for row in csv.DictReader(handle)
            if row["has_pubchem_smiles"] == "true" and (row["pubchem_smiles"] or "").strip()
        }

    pairs_path = resolve_project_path(paths_cfg["ddinter_pairs"])
    pairs: list[SeverityPair] = []
    with pairs_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            level = row["Level"]
            if level not in allowed_levels:
                continue
            da, db = row["DDInterID_A"], row["DDInterID_B"]
            if da not in drug_records or db not in drug_records:
                continue
            pairs.append(
                SeverityPair(
                    pair_key=row["pair_key"],
                    drug_a=da,
                    drug_b=db,
                    level=level,
                    y_binary=1 if level == "Major" else 0,
                    y_multiclass=LEVEL_TO_CLASS[level],
                )
            )
    return drug_records, pairs


def build_drug_wise_split(
    pairs: list[SeverityPair],
    seed: int,
    test_fraction: float = 0.20,
    val_fraction: float = 0.10,
) -> DrugWiseSplit:
    """Split drugs into train/val/test and partition pairs into S0/S1/S2."""
    active_drugs = sorted({p.drug_a for p in pairs} | {p.drug_b for p in pairs})
    rng = np.random.default_rng(seed)
    shuffled = list(active_drugs)
    rng.shuffle(shuffled)

    n_total = len(shuffled)
    n_test = int(round(test_fraction * n_total))
    n_val = int(round(val_fraction * n_total))

    test_drugs = set(shuffled[:n_test])
    val_drugs = set(shuffled[n_test : n_test + n_val])
    train_drugs = set(shuffled[n_test + n_val :])

    train_train_pairs: list[SeverityPair] = []
    val_s1_raw: list[SeverityPair] = []
    val_s2: list[SeverityPair] = []
    test_s1_raw: list[SeverityPair] = []
    test_s2: list[SeverityPair] = []

    for pair in pairs:
        a, b = pair.drug_a, pair.drug_b
        a_tr, b_tr = a in train_drugs, b in train_drugs
        a_va, b_va = a in val_drugs, b in val_drugs
        a_te, b_te = a in test_drugs, b in test_drugs

        if a_tr and b_tr:
            train_train_pairs.append(pair)
        elif (a_va and b_tr) or (b_va and a_tr):
            val_s1_raw.append(pair)
        elif a_va and b_va:
            val_s2.append(pair)
        elif (a_te and b_tr) or (b_te and a_tr):
            test_s1_raw.append(pair)
        elif a_te and b_te:
            test_s2.append(pair)
        # Cross-pairs between val_drugs and test_drugs are excluded to prevent overlap.

    # Hold out 10% of train-train pairs for val_S0 and 10% for test_S0 (80% train).
    idx = np.arange(len(train_train_pairs))
    rng.shuffle(idx)
    n_tt = len(train_train_pairs)
    n_val_s0 = int(round(0.10 * n_tt))
    n_test_s0 = int(round(0.10 * n_tt))

    val_s0_cand = [train_train_pairs[i] for i in idx[:n_val_s0]]
    test_s0_cand = [train_train_pairs[i] for i in idx[n_val_s0 : n_val_s0 + n_test_s0]]
    train_pairs = [train_train_pairs[i] for i in idx[n_val_s0 + n_test_s0 :]]

    # Guarantee every drug appearing in S0 (and the train-side of S1) appears in train_pairs.
    train_seen = {p.drug_a for p in train_pairs} | {p.drug_b for p in train_pairs}
    val_s0: list[SeverityPair] = []
    for p in val_s0_cand:
        if p.drug_a in train_seen and p.drug_b in train_seen:
            val_s0.append(p)
        else:
            train_pairs.append(p)
            train_seen.add(p.drug_a)
            train_seen.add(p.drug_b)

    test_s0: list[SeverityPair] = []
    for p in test_s0_cand:
        if p.drug_a in train_seen and p.drug_b in train_seen:
            test_s0.append(p)
        else:
            train_pairs.append(p)
            train_seen.add(p.drug_a)
            train_seen.add(p.drug_b)

    val_s1 = [
        p for p in val_s1_raw
        if (p.drug_a in train_seen) or (p.drug_b in train_seen)
    ]
    test_s1 = [
        p for p in test_s1_raw
        if (p.drug_a in train_seen) or (p.drug_b in train_seen)
    ]

    return DrugWiseSplit(
        seed=seed,
        train_drugs=train_drugs,
        val_drugs=val_drugs,
        test_drugs=test_drugs,
        train_seen_drugs=train_seen,
        train=train_pairs,
        val_s0=val_s0,
        val_s1=val_s1,
        val_s2=val_s2,
        test_s0=test_s0,
        test_s1=test_s1,
        test_s2=test_s2,
    )


def summarize_split(split: DrugWiseSplit) -> dict[str, Any]:
    """Return counts and Major rates for each partition of a split."""
    def _stats(items: list[SeverityPair]) -> dict[str, Any]:
        n = len(items)
        maj = sum(p.y_binary for p in items)
        return {
            "n_pairs": n,
            "n_major": maj,
            "major_rate": round(maj / n, 4) if n else 0.0,
        }

    return {
        "seed": split.seed,
        "near_duplicate_filter_status": split.near_duplicate_filter_status,
        "n_train_drugs": len(split.train_drugs),
        "n_train_seen_drugs": len(split.train_seen_drugs),
        "n_val_drugs": len(split.val_drugs),
        "n_test_drugs": len(split.test_drugs),
        "partitions": {
            "train": _stats(split.train),
            "val_S0": _stats(split.val_s0),
            "val_S1": _stats(split.val_s1),
            "val_S2": _stats(split.val_s2),
            "test_S0": _stats(split.test_s0),
            "test_S1": _stats(split.test_s1),
            "test_S2": _stats(split.test_s2),
        },
    }
