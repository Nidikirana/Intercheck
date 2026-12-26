"""Unit tests for prescription OCR parser and POST /api/prescription/parse validation.

Uses synthetic text lines and synthetic Pillow images only (no real patient data).
Calls FastAPI endpoint handlers directly (matching tests/test_api.py) so tests run
without requiring httpx2.
"""
from __future__ import annotations

import asyncio
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException, UploadFile
from PIL import Image

from api.main import _validate_and_prepare_image, parse_prescription
from api.ocr import OcrResult
from api.prescription_parser import (
    classify_confidence,
    clean_medicine_line,
    extract_candidate_lines,
    is_header_or_metadata_line,
    parse_prescription_lines,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


class _FakeResolver:
    """Minimal stand-in matching BrandResolver's public methods for pure unit tests."""

    def __init__(self) -> None:
        self._brands = {
            "augmentin 625 duo tablet": ("Augmentin 625 Duo Tablet", ["amoxicillin", "clavulanic acid"]),
            "dolo 650 tablet": ("Dolo 650 Tablet", ["acetaminophen"]),
            "azithral 500 tablet": ("Azithral 500 Tablet", ["azithromycin"]),
            "zerodol-p tablet": ("Zerodol-P Tablet", ["aceclofenac", "acetaminophen"]),
            "ecosprin 75 tablet": ("Ecosprin 75 Tablet", ["acetylsalicylic acid"]),
            "pan 40 tablet": ("Pan 40 Tablet", ["pantoprazole"]),
        }

    def lookup_brand_exact_or_fuzzy(self, name: str):
        q = name.strip().lower()
        if q in self._brands:
            brand, ings = self._brands[q]
            return brand, ings, 1.0
        for key, (brand, ings) in self._brands.items():
            if q in key:
                return brand, ings, 0.92
        return None, [q], 0.0

    def map_ingredient(self, raw_ingredient: str):
        return {"name": raw_ingredient.strip().lower()}

    def search_brands(self, query: str, limit: int = 12):
        q = query.strip().lower()
        out = []
        for key, (brand, ings) in self._brands.items():
            if q in key:
                out.append({"brand": brand, "ingredients": ings})
        return out[:limit]


def _make_upload(filename: str, payload: bytes) -> UploadFile:
    return UploadFile(filename=filename, file=BytesIO(payload))


def test_drops_headers_patient_doctor_dates_and_phones():
    lines = [
        "City Care Clinic",
        "Dr. Example Physician MBBS MD",
        "Patient Name: Test Person",
        "Age: 42 / Sex: F",
        "Date: 12/05/2026",
        "Address: 10 Sample Road, Bengaluru",
        "Phone: +91 90000 00000",
        "Rx",
        "1. Tab. Augmentin 625 Duo 1-0-1 x 5 days after food",
        "2. Cap. Pan 40 OD before food",
    ]
    assert is_header_or_metadata_line("Dr. Example Physician MBBS MD")
    assert is_header_or_metadata_line("Patient Name: Test Person")
    assert is_header_or_metadata_line("Date: 12/05/2026")
    assert is_header_or_metadata_line("Phone: +91 90000 00000")
    assert is_header_or_metadata_line("Rx")

    candidates = extract_candidate_lines(lines)
    cleaned = [c for _, c in candidates]
    assert cleaned == ["Augmentin 625 Duo", "Pan 40"]


def test_strips_prefixes_doses_timings_strengths_but_keeps_brand_numbers():
    assert clean_medicine_line("Tab. Dolo 650 1-0-1 x 3 days after food") == "Dolo 650"
    assert clean_medicine_line("Rx Cap Azithral 500 mg OD for 5 days") == "Azithral"
    assert clean_medicine_line("1. Tab Augmentin 625 Duo 500 mg BD") == "Augmentin 625 Duo"
    assert clean_medicine_line("Syp Zerodol-P 10 ml TDS SOS") == "Zerodol-P"
    assert clean_medicine_line("Inj Ecosprin 75 mg at night") == "Ecosprin"


def test_classify_confidence_thresholds():
    assert classify_confidence(0.95) == ("high", False)
    assert classify_confidence(0.90) == ("high", False)
    assert classify_confidence(0.89) == ("medium", True)
    assert classify_confidence(0.75) == ("medium", True)
    assert classify_confidence(0.74) == ("low", True)
    assert classify_confidence(0.0) == ("low", True)


def test_parse_prescription_lines_matches_and_excludes_metadata():
    lines = [
        "Dr. Fake Name, MD",
        "Patient: Demo User",
        "Date: 01/01/2026",
        "Tab. Augmentin 625 Duo 1-0-1 x 5 days after food",
        "Tab. Dolo 650 SOS",
    ]
    items = parse_prescription_lines(lines, _FakeResolver())
    assert len(items) == 2
    assert items[0]["cleaned_text"] == "Augmentin 625 Duo"
    assert items[0]["best_match"]["brand"] == "Augmentin 625 Duo Tablet"
    assert items[0]["confidence"] == "high"
    assert items[0]["needs_review"] is False
    serialized = str(items).lower()
    assert "fake name" not in serialized
    assert "demo user" not in serialized


def test_upload_rejects_wrong_file_type():
    with pytest.raises(HTTPException) as exc:
        _validate_and_prepare_image(b"not an image at all")
    assert exc.value.status_code in (400, 415)


def test_upload_rejects_non_jpeg_png_gif():
    buf = BytesIO()
    Image.new("RGB", (100, 100), color=(10, 20, 30)).save(buf, format="GIF")
    with pytest.raises(HTTPException) as exc:
        _validate_and_prepare_image(buf.getvalue())
    assert exc.value.status_code == 415


def test_upload_rejects_oversized_file():
    oversized = b"\x00" * (8 * 1024 * 1024 + 10)
    with pytest.raises(HTTPException) as exc:
        _validate_and_prepare_image(oversized)
    assert exc.value.status_code == 413


def test_upload_rejects_blank_unreadable_image():
    buf = BytesIO()
    Image.new("RGB", (400, 200), color=(255, 255, 255)).save(buf, format="PNG")
    with pytest.raises(HTTPException) as exc:
        _validate_and_prepare_image(buf.getvalue())
    assert exc.value.status_code == 422


def test_downscales_image_over_2000px():
    img = Image.new("RGB", (2800, 1400), color=(255, 255, 255))
    # Draw dark stripe so image is not detected as blank
    for x in range(100, 2700):
        for y in range(600, 800):
            img.putpixel((x, y), (10, 10, 10))
    buf = BytesIO()
    img.save(buf, format="PNG")
    prepared = _validate_and_prepare_image(buf.getvalue())
    assert max(prepared.size) == 2000


def test_endpoint_reports_unavailable_ocr_engine():
    img_path = FIXTURES_DIR / "prescription_1.png"
    assert img_path.exists()
    with patch(
        "api.main.run_ocr",
        return_value=OcrResult(engine="none", lines=[], warnings=[], errors=["mock unavailable"]),
    ):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(parse_prescription(_make_upload("rx.png", img_path.read_bytes())))
    assert exc.value.status_code == 503
    assert "unavailable" in str(exc.value.detail).lower()


def test_endpoint_rejects_when_no_medicines_found():
    img_path = FIXTURES_DIR / "prescription_1.png"
    with patch(
        "api.main.run_ocr",
        return_value=OcrResult(
            engine="rapidocr",
            lines=["Demo Clinic", "Patient Name: Test", "Date: 01/01/2026"],
            warnings=[],
            errors=[],
        ),
    ):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(parse_prescription(_make_upload("rx.png", img_path.read_bytes())))
    assert exc.value.status_code == 422
    assert "no medicine" in str(exc.value.detail).lower()


def test_endpoint_contract_and_wording_with_mocked_ocr():
    img_path = FIXTURES_DIR / "prescription_1.png"
    assert img_path.exists()
    fake_ocr = OcrResult(
        engine="rapidocr",
        lines=[
            "Dr. Synthetic Doctor MBBS",
            "Patient Name: Fake Patient",
            "Date: 02/03/2026",
            "Tab. Augmentin 625 Duo 1-0-1 x 5 days",
            "Tab. Dolo 650 SOS after food",
        ],
        warnings=[],
        errors=[],
    )
    with patch("api.main.run_ocr", return_value=fake_ocr):
        resp = asyncio.run(parse_prescription(_make_upload("rx.png", img_path.read_bytes())))
    data = resp.model_dump()
    assert data["engine"] == "rapidocr"
    assert "disclaimer" in data
    assert len(data["items"]) == 2
    for banned in ("safe", "dangerous", "bad"):
        assert banned not in data["disclaimer"].lower()
    body_lower = str(data).lower()
    assert "fake patient" not in body_lower
    assert "synthetic doctor" not in body_lower
    for item in data["items"]:
        assert item["best_match"] is None or len(item["alternatives"]) <= 3
        assert item["confidence"] in ("high", "medium", "low")
        assert isinstance(item["needs_review"], bool)
        assert "dose" not in item and "timing" not in item
