"""Pure, unit-testable functions for parsing OCR text from prescriptions.

Why this exists: separates noisy OCR cleanup (removing headers, patient/doctor
lines, doses, timings, and strength units while preserving brand numbers like
650/625) from HTTP routing and OCR execution so every rule can be unit tested
with synthetic text only.

Privacy & safety rules:
  - Never returns patient details, doctor details, doses, or timings.
  - Never logs OCR text.
  - Never claims parsed names are accurate; assigns confidence bands and
    needs_review flags so the user confirms every medicine manually.
"""
from __future__ import annotations

import re
from typing import Any

from rapidfuzz import fuzz

# Lines matching any of these are dropped as headers / patient / doctor / contact info.
_HEADER_OR_METADATA_PATTERNS = [
    re.compile(r"^\s*(?:rx|r[ₓx]|prescription|medical\s+prescription)\b[\s.:-]*$", re.I),
    re.compile(r"\b(?:clinic|hospital|pharmacy|chemist|nursing\s+home|medical\s+cent(?:re|er)|polyclinic|diagnostics|dispensary|healthcare)\b", re.I),
    re.compile(r"\b(?:patient(?:'s)?\s*name|pt\.?\s*name|dr\.?\s+[a-z]|doctor|physician|consultant|mbbs|md\b|ms\b|bds\b|reg(?:n|\.)?\s*no|registration\s*no)\b", re.I),
    re.compile(r"\b(?:age\s*[:/=-]?\s*\d|sex\s*[:/=-]|gender\s*[:/=-]|weight\s*[:/=-]|wt\.?\s*[:=]?\s*\d|height\s*[:/=-]|dob\b|b\.?p\.?\s*[:=]?\s*\d|pulse\s*[:=]?\s*\d|temp\.?\s*[:=]?\s*\d)\b", re.I),
    re.compile(r"\b(?:date|dated|dt\.?)\s*[:/-]?\s*\d", re.I),
    re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"),
    re.compile(r"\b(?:phone|ph\.?|tel\.?|mob\.?|mobile|call|contact|email|www\.|http)\b", re.I),
    re.compile(r"\+?\d[\d\s\-()]{7,}\d"),
    re.compile(r"\b(?:address|addr\.?|road|rd\.?|street|st\.?|nagar|colony|sector|phase|block|floor|pin\s*code|pincode|bangalore|bengaluru|mumbai|delhi|chennai|hyderabad|kolkata|pune|india|signature|sign\.?|follow[\s-]*up|next\s+visit|review\s+after|diagnosis|dx\b|complaints|c/o\b|allergies|advice)\b", re.I),
    re.compile(r"^\s*(?:name|patient|age|sex|date|mr\.?|mrs\.?|ms\.?|shri|smt\.?)\s*[:\-]", re.I),
]

# Leading list markers and dosage-form prefixes (e.g., "1. Tab.", "Rx Cap").
_LEADING_PREFIX_RE = re.compile(
    r"^\s*(?:(?:rx|r[ₓx])[\s.:-]+)?"
    r"(?:\d+\s*[.)\-:]\s*|[-*•]+\s*)?"
    r"(?:(?:tab(?:let)?s?|cap(?:sule)?s?|syp|syrup|inj(?:ection)?|drops?|susp(?:ension)?|"
    r"oint(?:ment)?|cream|gel|lotion|powder|sachet|spray|inhaler|neb|respule|sol(?:ution)?|"
    r"t\.|c\.)\s*\.?\s+)+",
    re.I,
)

# Standalone leading "Rx " or numbering when no dosage-form prefix follows.
_LEADING_BULLET_OR_RX_RE = re.compile(
    r"^\s*(?:(?:rx|r[ₓx])[\s.:-]+|\d+\s*[.)\-:]\s*|[-*•]+\s+)+",
    re.I,
)

# Dose/timing/frequency/duration expressions to remove from candidate lines.
_DOSE_AND_TIMING_PATTERNS = [
    # Numeric schedules like 1-0-1, 1 - 0 - 1, 0-0-1, 1+0+1
    re.compile(r"\b\d+(?:/\d+)?\s*[-–+]\s*\d+(?:/\d+)?\s*[-–+]\s*\d+(?:/\d+)?(?:\s*[-–+]\s*\d+(?:/\d+)?)?\b"),
    # Duration like "x 5 days", "for 7 days", "x 2 weeks", "3 days", "for 1 month"
    re.compile(r"(?:\b(?:x|for|times?\s+for)\s*)?\b\d+\s*(?:day|days|week|weeks|wk|wks|month|months|mo|hr|hrs|hour|hours)\b", re.I),
    # Trailing "x 5" or "x10" strip count / quantity
    re.compile(r"\b[x×]\s*\d+\b", re.I),
    # Food/timing instructions
    re.compile(
        r"\b(?:after|before|with|without)\s+(?:food|meals?|breakfast|lunch|dinner|water|milk)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:at\s+night|at\s+bedtime|empty\s+stomach|every\s+\d+\s*(?:hrs?|hours?)|"
        r"once\s+(?:a\s+)?daily|twice\s+(?:a\s+)?daily|thrice\s+(?:a\s+)?daily|"
        r"daily|morning|evening|night|alternate\s+day|as\s+needed|when\s+needed)\b",
        re.I,
    ),
    # Standard medical abbreviations for frequency/timing
    re.compile(r"\b(?:o\.?d\.?|b\.?d\.?|b\.?i\.?d\.?|t\.?d\.?s\.?|t\.?i\.?d\.?|q\.?i\.?d\.?|q\.?d\.?|h\.?s\.?|s\.?o\.?s\.?|p\.?r\.?n\.?|stat|ac|pc|po|iv|im|sc)\b", re.I),
    # Standalone dosage counts like "1 tab", "2 caps", "5 ml"
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:tabs?|tablets?|caps?|capsules?|puffs?|drops?|tsp|tbsp|sachets?|vials?|amps?|units?)\b", re.I),
]

# Strength expressions WITH units (e.g., "500 mg", "2.5mcg", "10 ml", "5%", "200 IU").
# Intentionally does NOT strip bare numbers like "650" in "Dolo 650" or "625" in "Augmentin 625 Duo".
_STRENGTH_WITH_UNIT_RE = re.compile(
    r"\b\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?\s*(?:mg|mcg|µg|ug|gm|g|kg|ml|l|iu|meq|%|w/v|w/w)\b",
    re.I,
)

# Parenthetical notes that often contain salts/doses/timings on printed scripts.
_MULTI_SPACE_RE = re.compile(r"\s+")
_EDGE_PUNCT_RE = re.compile(r"^[\s,.;:/\\\-–—+()\[\]]+|[\s,.;:/\\\-–—+()\[\]]+$")
_HAS_LETTER_RE = re.compile(r"[A-Za-z]")


def split_ocr_lines(raw_text: str | list[str]) -> list[str]:
    """Normalize OCR output (string or list of lines) into non-empty stripped lines."""
    if isinstance(raw_text, str):
        return [line.strip() for line in raw_text.splitlines() if line.strip()]
    out: list[str] = []
    for entry in raw_text:
        for line in str(entry).splitlines():
            stripped = line.strip()
            if stripped:
                out.append(stripped)
    return out


def is_header_or_metadata_line(line: str) -> bool:
    """Return True if a line looks like clinic header, patient/doctor info, date, or phone."""
    s = line.strip()
    if not s or not _HAS_LETTER_RE.search(s):
        return True
    # Drop pure short punctuation / single-character OCR artifacts.
    alpha_chars = sum(1 for ch in s if ch.isalpha())
    if alpha_chars < 3:
        return True
    return any(pat.search(s) for pat in _HEADER_OR_METADATA_PATTERNS)


def clean_medicine_line(line: str) -> str:
    """Strip Rx/form prefixes, doses, timings, and strength-with-unit tokens.

    Preserves bare numbers that are part of Indian brand names (e.g. "Dolo 650",
    "Augmentin 625 Duo").
    """
    text = line.strip()
    # Strip trailing notes after "--" or ";" only if prefix still looks meaningful.
    text = _LEADING_PREFIX_RE.sub("", text)
    text = _LEADING_BULLET_OR_RX_RE.sub("", text)

    # Remove parenthetical strengths/notes like "(500mg)" or "(after food)".
    text = re.sub(r"\([^)]*\)", " ", text)

    for pat in _DOSE_AND_TIMING_PATTERNS:
        text = pat.sub(" ", text)

    text = _STRENGTH_WITH_UNIT_RE.sub(" ", text)

    # Collapse spaces and trim stray punctuation.
    text = _MULTI_SPACE_RE.sub(" ", text)
    text = _EDGE_PUNCT_RE.sub("", text)

    # Keep only if at least 3 letters remain.
    if sum(1 for ch in text if ch.isalpha()) < 3:
        return ""
    return text


def extract_candidate_lines(ocr_lines: str | list[str]) -> list[tuple[str, str]]:
    """Filter metadata lines and return (raw_text, cleaned_text) candidate pairs."""
    candidates: list[tuple[str, str]] = []
    seen_cleaned: set[str] = set()

    for raw in split_ocr_lines(ocr_lines):
        if is_header_or_metadata_line(raw):
            continue
        cleaned = clean_medicine_line(raw)
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen_cleaned:
            continue
        seen_cleaned.add(key)
        candidates.append((raw, cleaned))
    return candidates


def classify_confidence(score: float) -> tuple[str, bool]:
    """Map match score (0..1) to (confidence_label, needs_review)."""
    if score >= 0.90:
        return "high", False
    if score >= 0.75:
        return "medium", True
    return "low", True


def _score_candidate(query: str, brand: str) -> float:
    return round(float(fuzz.WRatio(query.lower(), brand.lower())) / 100.0, 4)


def match_candidate_to_brands(
    cleaned_text: str,
    resolver: Any,
    max_alternatives: int = 3,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Reuse BrandResolver search/fuzzy methods to rank best match + up to 3 alternatives."""
    ranked: list[dict[str, Any]] = []
    seen: set[str] = set()

    # 1. Exact or fuzzy match from existing resolver
    brand_match, _raw_ings, brand_conf = resolver.lookup_brand_exact_or_fuzzy(cleaned_text)
    if brand_match:
        # Resolve canonical/normalized ingredient names via existing search/map helpers
        mapped_ings = [resolver.map_ingredient(x)["name"] for x in _raw_ings]
        ranked.append(
            {
                "brand": brand_match,
                "ingredients": mapped_ings,
                "score": round(float(brand_conf), 4),
            }
        )
        seen.add(brand_match.lower())

    # 2. Additional candidates from existing resolver.search_brands
    search_hits = resolver.search_brands(cleaned_text, limit=12)
    # Also probe first token when a cleaned phrase has multiple words (e.g., "Augmentin 625 Duo")
    first_token = cleaned_text.split()[0] if cleaned_text.split() else ""
    if len(first_token) >= 3 and first_token.lower() != cleaned_text.lower():
        search_hits = list(search_hits) + list(resolver.search_brands(first_token, limit=12))

    for hit in search_hits:
        brand = hit.get("brand")
        if not brand or brand.lower() in seen:
            continue
        seen.add(brand.lower())
        ranked.append(
            {
                "brand": brand,
                "ingredients": list(hit.get("ingredients") or []),
                "score": _score_candidate(cleaned_text, brand),
            }
        )

    ranked.sort(key=lambda item: (-item["score"], len(item["brand"]), item["brand"]))

    if not ranked:
        return None, []
    best = ranked[0]
    alternatives = ranked[1 : 1 + max_alternatives]
    return best, alternatives


def parse_prescription_lines(
    ocr_lines: str | list[str],
    resolver: Any,
    max_alternatives: int = 3,
) -> list[dict[str, Any]]:
    """Parse OCR lines into brand-matched prescription items for user confirmation."""
    items: list[dict[str, Any]] = []
    for raw_text, cleaned_text in extract_candidate_lines(ocr_lines):
        best_match, alternatives = match_candidate_to_brands(
            cleaned_text,
            resolver,
            max_alternatives=max_alternatives,
        )
        score = best_match["score"] if best_match is not None else 0.0
        confidence, needs_review = classify_confidence(score)
        # Never echo patient/doctor details or timing/dose info in raw_text.
        items.append(
            {
                "raw_text": raw_text,
                "cleaned_text": cleaned_text,
                "best_match": best_match,
                "alternatives": alternatives,
                "confidence": confidence,
                "needs_review": needs_review,
            }
        )
    return items
