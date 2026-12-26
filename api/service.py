"""Backend service layer wiring BrandResolver, DDInter lookup, ML model, and Explainer.

Why this exists: separates FastAPI HTTP routing from model/index loading and
pair evaluation logic so both the API and unit tests share one source of truth.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from api.schemas import (
    CheckResponse,
    MatchedIngredient,
    MatchedMedicine,
    MedicineInput,
    PairCheckResult,
    PairExplanation,
)
from src.brand_mapper import BrandResolver
from src.config_utils import PROJECT_ROOT, load_config, resolve_project_path
from src.explain import HintExplainer

SEVERITY_SORT_ORDER = {"Major": 0, "Moderate": 1, "Minor": 2, "Unknown": 3}


class InterCheckService:
    """In-memory runtime service for medicine search, interaction checking, and metrics."""

    def __init__(self, config_path: Path | None = None) -> None:
        self.config = load_config(config_path)
        self.disclaimer = str(self.config["project"]["disclaimer"])
        paths_cfg = self.config["paths"]
        self.reports_dir = resolve_project_path(paths_cfg["reports"])

        self.resolver = BrandResolver.from_config(config_path)

        # Load DDInter known pairs lookup and adjacency for Stage 10 partner analogs
        self.ddinter_pairs: dict[str, str] = {}
        self.known_pairs_by_drug: dict[str, list[tuple[str, str]]] = defaultdict(list)
        pairs_path = resolve_project_path(paths_cfg["ddinter_pairs"])
        with pairs_path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                key = row["pair_key"]
                level = row["Level"]
                self.ddinter_pairs[key] = level
                self.known_pairs_by_drug[row["DDInterID_A"]].append((row["DDInterID_B"], level))
                self.known_pairs_by_drug[row["DDInterID_B"]].append((row["DDInterID_A"], level))

        bundle_path = PROJECT_ROOT / "models" / "intercheck_bundle.joblib"
        if not bundle_path.exists():
            raise FileNotFoundError(
                f"Trained model bundle not found at {bundle_path}. Run python -m src.train_and_eval first."
            )
        bundle = joblib.load(bundle_path)
        self.featurizer = bundle["featurizer"]
        self.lgbm_model = bundle["lgbm_model"]
        self.mlp_scaler = bundle["mlp_scaler"]
        self.mlp_model = bundle["mlp_model"]
        self.blend_weight = float(bundle["blend_weight"])
        self.calibrator = bundle["calibrator"]
        self.abstention_confidence_min = float(bundle["abstention_confidence_min"])
        self.explainer = HintExplainer(
            featurizer=self.featurizer,
            lgbm_model=self.lgbm_model,
            smiles_by_drug_id=bundle["smiles_by_drug_id"],
            name_by_drug_id=bundle["name_by_drug_id"],
            known_pairs_by_drug=self.known_pairs_by_drug,
        )

    def search_medicines(self, query: str, limit: int = 12) -> list[dict[str, Any]]:
        """Autocomplete search across Indian brand names and DDInter generics."""
        return self.resolver.search_brands(query, limit=limit)

    def _predict_pair_probability(self, smiles_a: str, smiles_b: str) -> float:
        x = self.featurizer.featurize_smiles_pair(smiles_a, smiles_b).reshape(1, -1)
        p_lgbm = float(self.lgbm_model.predict_proba(x)[0, 1])
        p_mlp = float(self.mlp_model.predict_proba(self.mlp_scaler.transform(x))[0, 1])
        p_raw = np.array([self.blend_weight * p_lgbm + (1.0 - self.blend_weight) * p_mlp])
        p_cal = float(self.calibrator.predict(p_raw)[0])
        return max(0.0, min(1.0, p_cal))

    def _evaluate_pair(self, ing_a: dict[str, Any], ing_b: dict[str, Any]) -> PairCheckResult:
        name_a = ing_a["name"]
        name_b = ing_b["name"]
        id_a = ing_a.get("ddinter_id")
        id_b = ing_b.get("ddinter_id")

        # 1. Exact DDInter v1 lookup if both ingredients map to DDInter IDs
        if id_a and id_b:
            pair_key = "||".join(sorted([id_a, id_b]))
            if pair_key in self.ddinter_pairs:
                sev = self.ddinter_pairs[pair_key]
                return PairCheckResult(
                    a=name_a,
                    b=name_b,
                    status="known",
                    severity=sev,  # type: ignore[arg-type]
                    source="DDInter v1",
                    probability_major=None,
                    abstained=False,
                    explanation=None,
                    note="Recorded in DDInter v1. Interaction that may need medical attention.",
                )

        # 2. Unrecorded in DDInter: check if both have PubChem SMILES for model hint
        smiles_a = (ing_a.get("smiles") or "").strip()
        smiles_b = (ing_b.get("smiles") or "").strip()
        if not smiles_a or not smiles_b:
            return PairCheckResult(
                a=name_a,
                b=name_b,
                status="unknown",
                severity=None,
                source=None,
                probability_major=None,
                abstained=True,
                explanation=None,
                note=(
                    "Not recorded in DDInter v1 and chemical structure (SMILES) is unavailable "
                    "for one or both ingredients. Missing record never means safe."
                ),
            )

        p_cal = self._predict_pair_probability(smiles_a, smiles_b)
        confidence = abs(p_cal - 0.5)
        if confidence < self.abstention_confidence_min:
            return PairCheckResult(
                a=name_a,
                b=name_b,
                status="unknown",
                severity=None,
                source=None,
                probability_major=None,
                abstained=True,
                explanation=None,
                note=(
                    f"Not recorded in DDInter v1. Model abstained because calibrated confidence "
                    f"({confidence:.3f}) is below the validation threshold "
                    f"({self.abstention_confidence_min:.3f}). Missing record never means safe."
                ),
            )

        exp_dict = self.explainer.explain_pair(
            smiles_a=smiles_a,
            smiles_b=smiles_b,
            drug_id_a=id_a,
            drug_id_b=id_b,
        )
        return PairCheckResult(
            a=name_a,
            b=name_b,
            status="hint",
            severity=None,
            source=None,
            probability_major=round(p_cal, 4),
            abstained=False,
            explanation=PairExplanation(**exp_dict),
            note=(
                "Not recorded in DDInter v1. Calibrated model hint only (SMILES n-gram features); "
                "missing record never means safe."
            ),
        )

    def check_medicines(self, medicines: list[MedicineInput]) -> CheckResponse:
        """Resolve medicines to ingredients and evaluate every distinct ingredient pair."""
        matched_list: list[MatchedMedicine] = []
        resolved_per_med: list[list[dict[str, Any]]] = []

        for med in medicines:
            res = self.resolver.resolve_medicine(med.name, med.ingredients_override)
            resolved_per_med.append(res["ingredients"])
            matched_list.append(
                MatchedMedicine(
                    input=res["input"],
                    brand_match=res["brand_match"],
                    ingredients=[
                        MatchedIngredient(
                            name=ing["name"],
                            ddinter_id=ing["ddinter_id"],
                            has_structure=ing["has_structure"],
                            match_confidence=ing["match_confidence"],
                            match_type=ing["match_type"],
                        )
                        for ing in res["ingredients"]
                    ],
                )
            )

        pair_results: list[PairCheckResult] = []
        seen_ing_pairs: set[tuple[str, str]] = set()

        if len(resolved_per_med) == 1:
            # Allow checking intra-medicine pairs when user inspects a single combination drug.
            ings = resolved_per_med[0]
            for i in range(len(ings)):
                for j in range(i + 1, len(ings)):
                    ia, ib = ings[i], ings[j]
                    if ia["name"] == ib["name"]:
                        continue
                    key = tuple(sorted([ia["name"], ib["name"]]))
                    if key in seen_ing_pairs:
                        continue
                    seen_ing_pairs.add(key)
                    pair_results.append(self._evaluate_pair(ia, ib))
        else:
            for i in range(len(resolved_per_med)):
                for j in range(i + 1, len(resolved_per_med)):
                    for ia in resolved_per_med[i]:
                        for ib in resolved_per_med[j]:
                            if ia["name"] == ib["name"]:
                                continue
                            key = tuple(sorted([ia["name"], ib["name"]]))
                            if key in seen_ing_pairs:
                                continue
                            seen_ing_pairs.add(key)
                            pair_results.append(self._evaluate_pair(ia, ib))

        def _sort_key(p: PairCheckResult) -> tuple[int, int, float]:
            if p.status == "known":
                return (0, SEVERITY_SORT_ORDER.get(p.severity or "Unknown", 3), 0.0)
            if p.status == "hint":
                return (1, 0, -(p.probability_major or 0.0))
            return (2, 0, 0.0)

        pair_results.sort(key=_sort_key)
        return CheckResponse(
            disclaimer=self.disclaimer,
            matched=matched_list,
            pairs=pair_results,
        )

    def get_metrics(self) -> dict[str, Any]:
        """Return saved evaluation, calibration, and risk-coverage metrics."""
        metrics_path = self.reports_dir / "metrics_summary.json"
        if not metrics_path.exists():
            raise FileNotFoundError(f"Saved metrics file not found: {metrics_path}")
        return json.loads(metrics_path.read_text(encoding="utf-8"))
