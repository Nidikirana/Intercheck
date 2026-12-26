"""Local OCR engine adapter for prescription-image parsing.

Why this exists: isolates OCR dependency loading so the FastAPI app gracefully
falls back across engines when an optional package or native DLL is unavailable
or blocked by OS security policy (such as Windows Application Control).

Engine priority:
  1. rapidocr_onnxruntime (local ONNX Runtime, in-memory numpy array)
  2. pytesseract (only if pytesseract imports AND the tesseract binary is on PATH)
  3. Optional cloud/LLM vision OCR (OFF by default; only active if
     INTERCHECK_ENABLE_CLOUD_OCR=1 is explicitly set in the environment).

Privacy: never writes images or OCR text to disk and never logs OCR text.
"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from PIL import Image


@dataclass
class OcrResult:
    """Structured result returned by the active OCR engine."""

    engine: str  # "rapidocr" | "tesseract" | "cloud" | "none"
    lines: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


_cached_rapidocr: Any | None = None
_rapidocr_error: str | None = None
_rapidocr_checked: bool = False


def _try_load_rapidocr() -> tuple[Any | None, str | None]:
    """Lazily import and initialize RapidOCR with onnxruntime."""
    global _cached_rapidocr, _rapidocr_error, _rapidocr_checked
    if _rapidocr_checked:
        return _cached_rapidocr, _rapidocr_error

    _rapidocr_checked = True
    try:
        from rapidocr_onnxruntime import RapidOCR

        _cached_rapidocr = RapidOCR()
        _rapidocr_error = None
    except Exception as exc:  # noqa: BLE001 — capture DLL/import/runtime errors verbatim
        _cached_rapidocr = None
        _rapidocr_error = f"{type(exc).__name__}: {exc}"
    return _cached_rapidocr, _rapidocr_error


def _run_rapidocr(image: Image.Image) -> tuple[list[str] | None, str | None]:
    engine, load_err = _try_load_rapidocr()
    if engine is None:
        return None, f"rapidocr unavailable ({load_err})"

    try:
        arr = np.asarray(image.convert("RGB"))
        raw_result, _ = engine(arr)
        lines: list[str] = []
        if raw_result:
            for item in raw_result:
                # RapidOCR returns [box, text, score] per detected line.
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    text = str(item[1]).strip()
                    if text:
                        lines.append(text)
        return lines, None
    except Exception as exc:  # noqa: BLE001
        return None, f"rapidocr runtime error ({type(exc).__name__}: {exc})"


def _run_tesseract(image: Image.Image) -> tuple[list[str] | None, str | None]:
    tesseract_path = shutil.which("tesseract")
    if not tesseract_path:
        return None, "tesseract executable not found on PATH"

    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = tesseract_path
        text = pytesseract.image_to_string(image.convert("RGB"))
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return lines, None
    except Exception as exc:  # noqa: BLE001
        return None, f"tesseract unavailable ({type(exc).__name__}: {exc})"


def _cloud_ocr_enabled() -> bool:
    return os.environ.get("INTERCHECK_ENABLE_CLOUD_OCR", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def _run_cloud_ocr_placeholder() -> tuple[list[str] | None, str | None]:
    """Explicit opt-in hook only; no external API credentials are stored here."""
    return (
        None,
        "Cloud/LLM vision OCR is explicitly enabled via INTERCHECK_ENABLE_CLOUD_OCR, "
        "but no provider adapter is configured in this build.",
    )


def run_ocr(image: Image.Image) -> OcrResult:
    """Run the first working OCR engine on an in-memory Pillow image."""
    errors: list[str] = []
    warnings: list[str] = []

    # 1. RapidOCR (onnxruntime)
    lines, err = _run_rapidocr(image)
    if lines is not None:
        return OcrResult(engine="rapidocr", lines=lines, warnings=warnings, errors=errors)
    if err:
        errors.append(err)

    # 2. Tesseract (pytesseract + system binary)
    lines, err = _run_tesseract(image)
    if lines is not None:
        return OcrResult(engine="tesseract", lines=lines, warnings=warnings, errors=errors)
    if err:
        errors.append(err)

    # 3. Cloud / LLM vision OCR (OFF by default)
    if _cloud_ocr_enabled():
        warnings.append(
            "Cloud OCR is enabled: the uploaded prescription image may leave this machine."
        )
        lines, err = _run_cloud_ocr_placeholder()
        if lines is not None:
            return OcrResult(engine="cloud", lines=lines, warnings=warnings, errors=errors)
        if err:
            errors.append(err)

    return OcrResult(engine="none", lines=[], warnings=warnings, errors=errors)
