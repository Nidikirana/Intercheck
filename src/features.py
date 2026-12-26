"""Stage 6: Symmetric drug-pair feature extraction from PubChem SMILES.

Why this exists: RDKit Morgan fingerprints (2048 bits) and RDKit physicochemical
descriptors are blocked by Windows Application Control in .venv312. Instead of
fabricating Morgan bits, this module builds an explicitly labeled, leakage-free
SMILES character n-gram + SMILES syntax feature representation fit ONLY on
training drugs, then combines drug vectors symmetrically:
    phi(A, B) = [u + v, |u - v|, u * v]
so phi(A, B) == phi(B, A) identically.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import StandardScaler

from src.splits import SeverityPair

SYNTAX_FEATURE_NAMES = [
    "smiles_log_len",
    "smiles_aromatic_atoms",
    "smiles_halogens",
    "smiles_ring_digits",
    "smiles_branch_depth_markers",
    "smiles_is_multi_fragment",
]


def _smiles_syntax_vector(smiles: str) -> np.ndarray:
    """Compute simple, exact syntactic counts directly observable from a SMILES string."""
    s = smiles.strip()
    n_aromatic = sum(1 for ch in s if ch in "cnos")
    n_halogens = s.count("Cl") + s.count("Br") + s.count("F") + s.count("I")
    n_digits = sum(1 for ch in s if ch.isdigit())
    n_branches = s.count("(")
    is_multi = 1.0 if "." in s else 0.0
    return np.array(
        [
            math.log1p(len(s)),
            math.log1p(n_aromatic),
            math.log1p(n_halogens),
            math.log1p(n_digits),
            math.log1p(n_branches),
            is_multi,
        ],
        dtype=np.float32,
    )


@dataclass
class SmilesPairFeaturizer:
    """Leakage-free symmetric SMILES n-gram + syntax pair featurizer."""

    vectorizer: TfidfVectorizer
    syntax_scaler: StandardScaler
    drug_feature_names: list[str]
    pair_feature_names: list[str]
    feature_mode: str = "smiles_char_ngram_v1_rdkit_blocked"

    @classmethod
    def fit(
        cls,
        train_drug_ids: Iterable[str],
        smiles_by_drug_id: dict[str, str],
        max_ngram_features: int = 128,
    ) -> "SmilesPairFeaturizer":
        """Fit TF-IDF n-grams and syntax scaler strictly on training drugs."""
        ordered_ids = sorted(set(train_drug_ids))
        train_smiles = [smiles_by_drug_id[did] for did in ordered_ids]

        vectorizer = TfidfVectorizer(
            analyzer="char",
            ngram_range=(2, 4),
            min_df=2,
            max_features=max_ngram_features,
            lowercase=False,
            dtype=np.float32,
        )
        vectorizer.fit(train_smiles)

        syntax_mat = np.vstack([_smiles_syntax_vector(s) for s in train_smiles])
        scaler = StandardScaler()
        scaler.fit(syntax_mat)

        ngram_names = [f"smiles_ngram:{tok}" for tok in vectorizer.get_feature_names_out()]
        drug_names = ngram_names + SYNTAX_FEATURE_NAMES
        pair_names = (
            [f"sum:{n}" for n in drug_names]
            + [f"absdiff:{n}" for n in drug_names]
            + [f"prod:{n}" for n in drug_names]
        )
        return cls(
            vectorizer=vectorizer,
            syntax_scaler=scaler,
            drug_feature_names=drug_names,
            pair_feature_names=pair_names,
        )

    def encode_smiles(self, smiles: str) -> np.ndarray:
        """Encode a single SMILES string into a 1D float32 drug feature vector."""
        tfidf_vec = self.vectorizer.transform([smiles.strip()]).toarray().astype(np.float32)[0]
        syn_vec = self.syntax_scaler.transform(
            _smiles_syntax_vector(smiles).reshape(1, -1)
        ).astype(np.float32)[0]
        return np.concatenate([tfidf_vec, syn_vec], axis=0)

    def encode_drug_cache(self, smiles_by_drug_id: dict[str, str]) -> dict[str, np.ndarray]:
        """Pre-encode all known drug SMILES for fast batch pair featurization."""
        ordered_ids = sorted(smiles_by_drug_id)
        if not ordered_ids:
            return {}
        smiles_list = [smiles_by_drug_id[did].strip() for did in ordered_ids]
        tfidf_mat = self.vectorizer.transform(smiles_list).toarray().astype(np.float32)
        syn_raw = np.vstack([_smiles_syntax_vector(s) for s in smiles_list])
        syn_mat = self.syntax_scaler.transform(syn_raw).astype(np.float32)
        full = np.hstack([tfidf_mat, syn_mat])
        return {did: full[i] for i, did in enumerate(ordered_ids)}

    @staticmethod
    def combine_pair_vectors(vec_a: np.ndarray, vec_b: np.ndarray) -> np.ndarray:
        """Symmetrically combine two drug vectors: [a+b, |a-b|, a*b]."""
        return np.concatenate(
            [vec_a + vec_b, np.abs(vec_a - vec_b), vec_a * vec_b],
            axis=-1,
        ).astype(np.float32)

    def featurize_pairs(
        self,
        pairs: list[SeverityPair],
        drug_cache: dict[str, np.ndarray],
    ) -> np.ndarray:
        """Build a 2D symmetric feature matrix for a list of SeverityPair objects."""
        if not pairs:
            return np.empty((0, len(self.pair_feature_names)), dtype=np.float32)
        mat_a = np.vstack([drug_cache[p.drug_a] for p in pairs])
        mat_b = np.vstack([drug_cache[p.drug_b] for p in pairs])
        return np.hstack(
            [mat_a + mat_b, np.abs(mat_a - mat_b), mat_a * mat_b]
        ).astype(np.float32)

    def featurize_smiles_pair(self, smiles_a: str, smiles_b: str) -> np.ndarray:
        """Build a 1D symmetric feature vector directly from two SMILES strings."""
        vec_a = self.encode_smiles(smiles_a)
        vec_b = self.encode_smiles(smiles_b)
        return self.combine_pair_vectors(vec_a, vec_b)
