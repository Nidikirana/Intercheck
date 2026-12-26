"""Stage 12: FastAPI service matching the API contract in FRONTEND.md.

Why this exists: exposes GET /api/medicines/search, POST /api/check, and
GET /api/metrics with CORS enabled for http://localhost:5173 so the React
frontend can perform real brand-name resolution, DDInter lookups, calibrated
hint predictions, and evidence visualization.
"""
from __future__ import annotations

from functools import lru_cache
from io import BytesIO
from typing import Any

import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image, ImageOps, UnidentifiedImageError

from api.ocr import run_ocr
from api.prescription_parser import parse_prescription_lines
from api.schemas import (
    CheckRequest,
    CheckResponse,
    MedicineSearchResult,
    PrescriptionParseResponse,
)
from api.service import InterCheckService
from src.config_utils import load_config

MAX_PRESCRIPTION_BYTES = 8 * 1024 * 1024  # 8 MB
MAX_IMAGE_LONG_SIDE_PX = 2000
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG"}
MIN_IMAGE_DIMENSION_PX = 32
MIN_IMAGE_STDDEV = 3.0  # Detects blank / nearly solid unreadable images
PRESCRIPTION_DISCLAIMER = (
    "Research prototype. Not medical advice. Extracted names may be wrong — "
    "please confirm every medicine against your prescription and ask a doctor or pharmacist."
)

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


def _validate_and_prepare_image(raw_bytes: bytes) -> Image.Image:
    """Validate uploaded bytes as JPEG/PNG via Pillow, check readability, and downscale in memory."""
    if not raw_bytes:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty. Please upload a JPEG or PNG prescription image.",
        )
    if len(raw_bytes) > MAX_PRESCRIPTION_BYTES:
        raise HTTPException(
            status_code=413,
            detail="File is too large. Please upload an image that is 8 MB or smaller.",
        )

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            if img_format not in ALLOWED_IMAGE_FORMATS:
                raise HTTPException(
                    status_code=415,
                    detail="Unsupported file type. Please upload a JPEG or PNG image.",
                )
            img.load()
            prepared = ImageOps.exif_transpose(img).convert("RGB")
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail="This file could not be read as a valid JPEG or PNG image.",
        ) from exc

    width, height = prepared.size
    if width < MIN_IMAGE_DIMENSION_PX or height < MIN_IMAGE_DIMENSION_PX:
        raise HTTPException(
            status_code=422,
            detail="Image resolution is too small to read. Please upload a clearer photo.",
        )

    gray = np.asarray(prepared.convert("L"), dtype=np.float32)
    if float(np.std(gray)) < MIN_IMAGE_STDDEV:
        raise HTTPException(
            status_code=422,
            detail="Image appears blank or too blurry to read. Please upload a clearer photo.",
        )

    long_side = max(width, height)
    if long_side > MAX_IMAGE_LONG_SIDE_PX:
        scale = MAX_IMAGE_LONG_SIDE_PX / float(long_side)
        new_size = (max(1, int(round(width * scale))), max(1, int(round(height * scale))))
        prepared = prepared.resize(new_size, Image.Resampling.LANCZOS)

    return prepared


@app.post("/api/prescription/parse", response_model=PrescriptionParseResponse)
async def parse_prescription(file: UploadFile = File(...)) -> PrescriptionParseResponse:
    """Read a prescription image in memory and return candidate medicine names for confirmation."""
    raw_bytes = await file.read(MAX_PRESCRIPTION_BYTES + 1)
    image = _validate_and_prepare_image(raw_bytes)

    ocr_result = run_ocr(image)
    if ocr_result.engine == "none":
        detail = "OCR engine is unavailable on this machine."
        if ocr_result.errors:
            detail = f"{detail} Details: {'; '.join(ocr_result.errors)}"
        raise HTTPException(status_code=503, detail=detail)

    if not ocr_result.lines:
        raise HTTPException(
            status_code=422,
            detail="No readable text was found in the image. Please upload a clearer, well-lit photo.",
        )

    service = get_service()
    items = parse_prescription_lines(ocr_result.lines, service.resolver)
    if not items:
        raise HTTPException(
            status_code=422,
            detail="No medicine names could be identified in this image. Please enter them manually.",
        )

    warnings = list(ocr_result.warnings)
    if any(item["needs_review"] for item in items):
        warnings.append(
            "One or more extracted names have medium or low match confidence. Please review and confirm every medicine."
        )

    return PrescriptionParseResponse(
        disclaimer=PRESCRIPTION_DISCLAIMER,
        engine=ocr_result.engine,  # type: ignore[arg-type]
        items=items,
        warnings=warnings,
    )
