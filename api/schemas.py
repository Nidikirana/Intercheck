"""Pydantic request and response schemas matching FRONTEND.md API contract."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class MedicineSearchResult(BaseModel):
    brand: str
    ingredients: list[str]


class MedicineInput(BaseModel):
    name: str = Field(..., min_length=1, description="Indian brand name or generic drug name")
    ingredients_override: list[str] | None = Field(
        default=None,
        description="Optional user-edited list of active ingredients",
    )


class CheckRequest(BaseModel):
    medicines: list[MedicineInput] = Field(..., min_length=1)


class MatchedIngredient(BaseModel):
    name: str
    ddinter_id: str | None = None
    has_structure: bool
    match_confidence: float
    match_type: str | None = None


class MatchedMedicine(BaseModel):
    input: str
    brand_match: str | None = None
    ingredients: list[MatchedIngredient]


class SimilarDrugHint(BaseModel):
    name: str
    tanimoto: float | None = None
    smiles_similarity: float | None = None
    partner_severity: str


class FeatureEffectHint(BaseModel):
    label: str
    effect: str
    shap_value: float | None = None


class PairExplanation(BaseModel):
    similar_drugs: list[SimilarDrugHint]
    top_features: list[FeatureEffectHint]
    disclaimer_label: str | None = None


class PairCheckResult(BaseModel):
    a: str
    b: str
    status: Literal["known", "hint", "unknown"]
    severity: Literal["Major", "Moderate", "Minor", "Unknown"] | None = None
    source: str | None = None
    probability_major: float | None = None
    abstained: bool
    explanation: PairExplanation | None = None
    note: str


class CheckResponse(BaseModel):
    disclaimer: str
    matched: list[MatchedMedicine]
    pairs: list[PairCheckResult]


class BrandMatchCandidate(BaseModel):
    brand: str
    ingredients: list[str]
    score: float = Field(..., ge=0.0, le=1.0)


class PrescriptionParseItem(BaseModel):
    raw_text: str
    cleaned_text: str
    best_match: BrandMatchCandidate | None = None
    alternatives: list[BrandMatchCandidate] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"]
    needs_review: bool


class PrescriptionParseResponse(BaseModel):
    disclaimer: str
    engine: Literal["rapidocr", "tesseract", "cloud", "none"]
    items: list[PrescriptionParseItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
