"""Stage 10: Hint explanations (SHAP over SMILES features + partner analogs).

Why this exists: provides interpretable hints for unrecorded pair predictions
using SHAP TreeExplainer over the trained LightGBM SMILES-feature model and
SMILES 3-gram Jaccard similarity to known DDInter partners. RDKit Tanimoto
similarity and substructure bit drawings are unavailable on this Windows host
because RDKit is blocked by Application Control; all outputs are explicitly
labeled as hints, not proven mechanisms.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import shap

from src.features import SmilesPairFeaturizer


def _humanize_feature_name(raw_name: str) -> str:
    """Turn internal feature names like 'sum:smiles_ngram:c1cc' into readable labels."""
    if ":" not in raw_name:
        return raw_name
    op, rest = raw_name.split(":", 1)
    op_label = {
        "sum": "Combined",
        "absdiff": "Difference in",
        "prod": "Co-occurrence of",
    }.get(op, op)

    readable_map = {
        "smiles_log_len": "SMILES sequence length",
        "smiles_aromatic_atoms": "aromatic atom count",
        "smiles_halogens": "halogen atom count (F/Cl/Br/I)",
        "smiles_ring_digits": "ring-closure digit count",
        "smiles_branch_depth_markers": "branching parenthesis count",
        "smiles_is_multi_fragment": "multi-fragment indicator",
    }
    if rest in readable_map:
        return f"{op_label} {readable_map[rest]}"
    if rest.startswith("smiles_ngram:"):
        tok = rest.split(":", 1)[1]
        return f"{op_label} SMILES motif '{tok}'"
    return f"{op_label} {rest}"


def _smiles_3grams(smiles: str) -> set[str]:
    s = smiles.strip()
    if len(s) < 3:
        return {s} if s else set()
    return {s[i : i + 3] for i in range(len(s) - 2)}


def smiles_jaccard(smiles_a: str, smiles_b: str) -> float:
    """Compute exact 3-gram Jaccard similarity between two SMILES strings."""
    ga = _smiles_3grams(smiles_a)
    gb = _smiles_3grams(smiles_b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


class HintExplainer:
    """Generates SHAP SMILES-feature hints and SMILES-analog partner lookups."""

    def __init__(
        self,
        featurizer: SmilesPairFeaturizer,
        lgbm_model: Any,
        smiles_by_drug_id: dict[str, str],
        name_by_drug_id: dict[str, str],
        known_pairs_by_drug: dict[str, list[tuple[str, str]]],
    ) -> None:
        self.featurizer = featurizer
        self.tree_explainer = shap.TreeExplainer(lgbm_model)
        self.smiles_by_drug_id = smiles_by_drug_id
        self.name_by_drug_id = name_by_drug_id
        self.known_pairs_by_drug = known_pairs_by_drug
        self._grams_cache = {
            did: _smiles_3grams(smi) for did, smi in smiles_by_drug_id.items() if smi
        }

    def explain_pair(
        self,
        smiles_a: str,
        smiles_b: str,
        drug_id_a: str | None = None,
        drug_id_b: str | None = None,
        top_k_features: int = 5,
        top_k_analogs: int = 3,
    ) -> dict[str, Any]:
        """Return SHAP feature effects and top SMILES-similar known partner interactions."""
        x = self.featurizer.featurize_smiles_pair(smiles_a, smiles_b).reshape(1, -1)
        shap_vals = self.tree_explainer.shap_values(x)
        if isinstance(shap_vals, list):
            # Binary LightGBM may return [neg_class, pos_class]
            vec = np.asarray(shap_vals[-1][0], dtype=np.float64)
        elif np.ndim(shap_vals) == 3:
            vec = np.asarray(shap_vals[0, :, -1], dtype=np.float64)
        else:
            vec = np.asarray(shap_vals[0], dtype=np.float64)

        top_idx = np.argsort(-np.abs(vec))[:top_k_features]
        top_features = []
        for idx in top_idx:
            val = float(vec[idx])
            direction = "increases Major probability" if val >= 0 else "decreases Major probability"
            top_features.append({
                "label": _humanize_feature_name(self.featurizer.pair_feature_names[int(idx)]),
                "effect": f"{direction} ({val:+.3f} log-odds)",
                "shap_value": round(val, 4),
            })

        similar_drugs: list[dict[str, Any]] = []
        candidates: list[tuple[float, str, str, str]] = []

        # Look up known interactions with partner B for analogs of A (and vice versa).
        for query_smiles, partner_id, exclude_id in (
            (smiles_a, drug_id_b, drug_id_a),
            (smiles_b, drug_id_a, drug_id_b),
        ):
            if not partner_id or partner_id not in self.known_pairs_by_drug:
                continue
            q_grams = _smiles_3grams(query_smiles)
            if not q_grams:
                continue
            partner_name = self.name_by_drug_id.get(partner_id, partner_id)
            for other_id, severity in self.known_pairs_by_drug[partner_id]:
                if other_id == exclude_id or other_id not in self._grams_cache:
                    continue
                o_grams = self._grams_cache[other_id]
                jacc = len(q_grams & o_grams) / len(q_grams | o_grams)
                other_name = self.name_by_drug_id.get(other_id, other_id)
                candidates.append((jacc, other_name, partner_name, severity))

        candidates.sort(key=lambda item: -item[0])
        seen_names: set[str] = set()
        for jacc, other_name, partner_name, severity in candidates:
            if other_name in seen_names:
                continue
            seen_names.add(other_name)
            similar_drugs.append({
                "name": f"{other_name} (with {partner_name})",
                "tanimoto": None,
                "smiles_similarity": round(jacc, 3),
                "partner_severity": severity,
            })
            if len(similar_drugs) >= top_k_analogs:
                break

        return {
            "similar_drugs": similar_drugs,
            "top_features": top_features,
            "disclaimer_label": "Hints, not proven mechanisms (SMILES-motif SHAP & SMILES 3-gram Jaccard; RDKit Tanimoto/substructure mapping unavailable on Windows).",
        }
