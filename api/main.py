"""Stage 12: FastAPI service matching the API contract in FRONTEND.md.

Why this exists: exposes GET /api/medicines/search, POST /api/check, and
GET /api/metrics with CORS enabled for http://localhost:5173 so the React
frontend can perform real brand-name resolution, DDInter lookups, calibrated
hint predictions, and evidence visualization.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from api.schemas import CheckRequest, CheckResponse, MedicineSearchResult
from api.service import InterCheckService
from src.config_utils import load_config

config = load_config()
cors_origins = list(config.get("api", {}).get("cors_origins", ["http://localhost:5173"]))
if "http://127.0.0.1:5173" not in cors_origins:
    cors_origins.append("http://127.0.0.1:5173")

app = FastAPI(
    title="InterCheck API",
    description=(
        "Research prototype for cold-start-aware drug interaction severity checking "
        "with uncertainty abstention and Indian brand-name support. Not medical advice."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@lru_cache(maxsize=1)
def get_service() -> InterCheckService:
    """Lazily initialize and cache the InterCheckService singleton."""
    return InterCheckService()


@app.get("/api/health")
def health() -> dict[str, str]:
    """Simple readiness probe."""
    return {"status": "ok"}


@app.get("/api/medicines/search", response_model=list[MedicineSearchResult])
def search_medicines(
    q: str = Query(..., min_length=1, max_length=100, description="Search query"),
    limit: int = Query(12, ge=1, le=30),
) -> list[dict[str, Any]]:
    """Autocomplete search for Indian medicine brand names and generic names."""
    cleaned = q.strip()
    if not cleaned:
        raise HTTPException(status_code=422, detail="Search query cannot be empty.")
    service = get_service()
    return service.search_medicines(cleaned, limit=limit)


@app.post("/api/check", response_model=CheckResponse)
def check_interactions(payload: CheckRequest) -> CheckResponse:
    """Map selected medicines to ingredients and return Known/Hint/Unknown pairs."""
    cleaned_meds = [m for m in payload.medicines if m.name.strip()]
    if not cleaned_meds:
        raise HTTPException(status_code=422, detail="At least one valid medicine name is required.")

    service = get_service()
    response = service.check_medicines(cleaned_meds)
    total_ingredients = sum(len(m.ingredients) for m in response.matched)
    if total_ingredients < 2:
        raise HTTPException(
            status_code=422,
            detail="Please enter at least two medicines (or a combination medicine with two ingredients) to check pairs.",
        )
    return response


@app.get("/api/metrics")
def get_metrics() -> dict[str, Any]:
    """Return saved Stage 7-9 model comparison, calibration, and risk-coverage metrics."""
    service = get_service()
    return service.get_metrics()
