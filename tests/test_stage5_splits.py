"""Leakage and definition tests for Stage 5 drug-wise S0/S1/S2 splits."""
from __future__ import annotations

from src.config_utils import load_config
from src.splits import build_drug_wise_split, load_eligible_drugs_and_pairs


def test_drug_wise_split_has_no_leakage_and_matches_s0_s1_s2() -> None:
    """Assert zero drug leakage into training and exact S0/S1/S2 membership."""
    config = load_config()
    drugs, pairs = load_eligible_drugs_and_pairs()
    assert len(pairs) == 103989

    split = build_drug_wise_split(
        pairs,
        seed=config["seeds"][0],
        test_fraction=config["splits"]["test_drug_fraction"],
        val_fraction=config["splits"]["val_drug_fraction"],
    )

    # Disjoint drug partitions
    assert split.train_drugs.isdisjoint(split.val_drugs)
    assert split.train_drugs.isdisjoint(split.test_drugs)
    assert split.val_drugs.isdisjoint(split.test_drugs)

    # No validation or test drug appears anywhere in train pairs
    assert split.train_seen_drugs.issubset(split.train_drugs)
    assert split.train_seen_drugs.isdisjoint(split.val_drugs)
    assert split.train_seen_drugs.isdisjoint(split.test_drugs)

    train_pair_keys = {p.pair_key for p in split.train}
    heldout_groups = [
        split.val_s0, split.val_s1, split.val_s2,
        split.test_s0, split.test_s1, split.test_s2,
    ]
    for grp in heldout_groups:
        assert train_pair_keys.isdisjoint({p.pair_key for p in grp})

    # S0: both drugs seen in training
    for p in split.test_s0:
        assert p.drug_a in split.train_seen_drugs and p.drug_b in split.train_seen_drugs
    # S1: exactly one test drug and one seen training drug
    for p in split.test_s1:
        a_te = p.drug_a in split.test_drugs
        b_te = p.drug_b in split.test_drugs
        assert a_te != b_te
        seen_side = p.drug_b if a_te else p.drug_a
        assert seen_side in split.train_seen_drugs
    # S2: both drugs are unseen test drugs
    for p in split.test_s2:
        assert p.drug_a in split.test_drugs and p.drug_b in split.test_drugs
