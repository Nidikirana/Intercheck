"""Symmetry and zero-leakage tests for Stage 6 pair featurization."""
from __future__ import annotations

import numpy as np

from src.features import SmilesPairFeaturizer
from src.splits import SeverityPair


def test_pair_features_are_strictly_symmetric() -> None:
    """featurize(A, B) must equal featurize(B, A) identically."""
    smiles_map = {
        "D1": "CC(=O)OC1=CC=CC=C1C(=O)O",
        "D2": "CC(=O)CC(C1=CC=CC=C1)C2=C(C3=CC=CC=C3OC2=O)O",
        "D3": "CCN(CC)CCOC(=O)C1=CC=C(C=C1)N",
    }
    featurizer = SmilesPairFeaturizer.fit(["D1", "D2", "D3"], smiles_map, max_ngram_features=32)
    cache = featurizer.encode_drug_cache(smiles_map)

    p_ab = SeverityPair("D1||D2", "D1", "D2", "Major", 1, 2)
    p_ba = SeverityPair("D1||D2", "D2", "D1", "Major", 1, 2)

    x_ab = featurizer.featurize_pairs([p_ab], cache)
    x_ba = featurizer.featurize_pairs([p_ba], cache)
    assert np.array_equal(x_ab, x_ba)

    direct_ab = featurizer.featurize_smiles_pair(smiles_map["D1"], smiles_map["D2"])
    direct_ba = featurizer.featurize_smiles_pair(smiles_map["D2"], smiles_map["D1"])
    assert np.array_equal(direct_ab, direct_ba)
    assert np.allclose(x_ab[0], direct_ab)
