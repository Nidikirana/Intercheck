"""Stage 12 FastAPI endpoint, Pydantic contract, and validation tests."""
from __future__ import annotations

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from api.main import check_interactions, get_metrics, health, search_medicines
from api.schemas import CheckRequest, MedicineInput


def test_health() -> None:
    assert health() == {"status": "ok"}


def test_medicines_search_contract() -> None:
    data = search_medicines(q="aug", limit=12)
    assert isinstance(data, list)
    assert len(data) > 0
    first = data[0]
    assert "brand" in first and "ingredients" in first
    assert isinstance(first["ingredients"], list)


def test_check_known_interaction_and_unrecorded_brand() -> None:
    req = CheckRequest(
        medicines=[
            MedicineInput(name="Warfarin", ingredients_override=None),
            MedicineInput(name="Acetylsalicylic acid", ingredients_override=None),
            MedicineInput(name="Zerodol-P Tablet", ingredients_override=None),
        ]
    )
    body = check_interactions(req).model_dump()
    assert "Research prototype" in body["disclaimer"]
    assert "safe" in body["disclaimer"]
    assert len(body["matched"]) == 3
    assert len(body["pairs"]) >= 3

    known_pair = [
        p for p in body["pairs"]
        if {p["a"], p["b"]} == {"warfarin", "acetylsalicylic acid"}
    ]
    assert len(known_pair) == 1
    assert known_pair[0]["status"] == "known"
    assert known_pair[0]["severity"] == "Major"
    assert known_pair[0]["source"] == "DDInter v1"
    assert known_pair[0]["abstained"] is False

    for p in body["pairs"]:
        if p["status"] == "hint":
            assert p["probability_major"] is not None
            assert 0.0 <= p["probability_major"] <= 1.0
            assert p["abstained"] is False
            assert p["explanation"] is not None
            assert len(p["explanation"]["top_features"]) > 0
        elif p["status"] == "unknown":
            assert p["abstained"] is True
            assert p["probability_major"] is None


def test_check_ingredients_override_and_validation_errors() -> None:
    with pytest.raises(ValidationError):
        CheckRequest(medicines=[])

    with pytest.raises(HTTPException) as exc_info:
        check_interactions(
            CheckRequest(medicines=[MedicineInput(name="Warfarin", ingredients_override=None)])
        )
    assert exc_info.value.status_code == 422

    # Verify user override replaces resolved ingredients cleanly
    override_resp = check_interactions(
        CheckRequest(
            medicines=[
                MedicineInput(name="Custom Med A", ingredients_override=["ibuprofen"]),
                MedicineInput(name="Custom Med B", ingredients_override=["acetylsalicylic acid"]),
            ]
        )
    ).model_dump()
    assert len(override_resp["pairs"]) == 1
    assert override_resp["pairs"][0]["status"] == "known"
    assert override_resp["pairs"][0]["severity"] == "Major"


def test_metrics_endpoint_contract() -> None:
    data = get_metrics()
    assert data["splits"] == ["S0", "S1", "S2"]
    assert len(data["models"]) >= 5
    for m in data["models"]:
        assert len(m["AUPRC"]) == 3
        assert len(m["AUROC"]) == 3
        assert len(m["recall_major"]) == 3
    assert "bins" in data["calibration"]
    assert "S0" in data["risk_coverage"]
    assert "S1" in data["risk_coverage"]
    assert "S2" in data["risk_coverage"]
