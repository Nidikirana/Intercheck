"""Stage 9: Probability calibration, ECE, reliability diagrams, and abstention.

Why this exists: calibrates predicted probabilities on validation drugs only
(comparing temperature scaling vs isotonic regression), measures Expected
Calibration Error (ECE) before and after calibration, chooses an abstention
confidence threshold on validation, and evaluates risk-coverage per test split.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import log_loss


def _clip_probs(p: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    return np.clip(p.astype(np.float64), eps, 1.0 - eps)


def _probs_to_logits(p: np.ndarray) -> np.ndarray:
    pc = _clip_probs(p)
    return np.log(pc / (1.0 - pc))


def _logits_to_probs(z: np.ndarray) -> np.ndarray:
    z_clip = np.clip(z, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-z_clip))


@dataclass
class TemperatureScaler:
    """Single-parameter logit temperature scaling calibrator."""

    temperature: float = 1.0

    @classmethod
    def fit(cls, p_val: np.ndarray, y_val: np.ndarray) -> "TemperatureScaler":
        logits = _probs_to_logits(p_val)

        def objective(temp: float) -> float:
            scaled = _logits_to_probs(logits / temp)
            return float(log_loss(y_val, _clip_probs(scaled), labels=[0, 1]))

        res = minimize_scalar(objective, bounds=(0.1, 10.0), method="bounded")
        return cls(temperature=float(res.x))

    def predict(self, p: np.ndarray) -> np.ndarray:
        return _logits_to_probs(_probs_to_logits(p) / self.temperature)


@dataclass
class IsotonicCalibrator:
    """Wrapper around scikit-learn IsotonicRegression for probability calibration."""

    iso: IsotonicRegression

    @classmethod
    def fit(cls, p_val: np.ndarray, y_val: np.ndarray) -> "IsotonicCalibrator":
        iso = IsotonicRegression(y_min=0.001, y_max=0.999, out_of_bounds="clip")
        iso.fit(p_val.astype(np.float64), y_val.astype(np.float64))
        return cls(iso=iso)

    def predict(self, p: np.ndarray) -> np.ndarray:
        return np.asarray(self.iso.predict(p.astype(np.float64)), dtype=np.float64)


def compute_ece_and_bins(
    y_true: np.ndarray,
    p_prob: np.ndarray,
    n_bins: int = 10,
) -> tuple[float, list[float], list[float | None], list[float | None], list[int]]:
    """Compute Expected Calibration Error (ECE) and per-bin reliability statistics."""
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    centers = [round(float(0.5 * (edges[i] + edges[i + 1])), 3) for i in range(n_bins)]
    observed: list[float | None] = []
    mean_pred: list[float | None] = []
    counts: list[int] = []

    n = len(y_true)
    ece = 0.0
    for i in range(n_bins):
        if i == n_bins - 1:
            mask = (p_prob >= edges[i]) & (p_prob <= edges[i + 1])
        else:
            mask = (p_prob >= edges[i]) & (p_prob < edges[i + 1])
        cnt = int(np.sum(mask))
        counts.append(cnt)
        if cnt == 0:
            observed.append(None)
            mean_pred.append(None)
        else:
            acc = float(np.mean(y_true[mask]))
            conf = float(np.mean(p_prob[mask]))
            observed.append(round(acc, 4))
            mean_pred.append(round(conf, 4))
            ece += (cnt / max(n, 1)) * abs(acc - conf)

    return round(float(ece), 5), centers, observed, mean_pred, counts


def compute_confidence(p_cal: np.ndarray) -> np.ndarray:
    """Confidence is defined in AGENTS.md as distance from the uncertain middle (0.5)."""
    return np.abs(p_cal - 0.5)


def select_abstention_threshold_on_val(
    p_val_cal: np.ndarray,
    target_coverage: float = 0.70,
) -> float:
    """Select minimum confidence threshold on validation to retain ~target_coverage."""
    conf = compute_confidence(p_val_cal)
    quantile = max(0.0, min(1.0, 1.0 - target_coverage))
    return round(float(np.quantile(conf, quantile)), 4)


def compute_risk_coverage(
    y_true: np.ndarray,
    p_cal: np.ndarray,
    decision_threshold: float = 0.50,
    target_coverages: tuple[float, ...] = (0.50, 0.70, 0.90),
) -> dict[str, Any]:
    """Compute risk-coverage curve and accuracy at specific coverage levels."""
    conf = compute_confidence(p_cal)
    y_hat = (p_cal >= decision_threshold).astype(np.int64)
    correct = (y_hat == y_true).astype(np.float64)

    order = np.argsort(-conf)
    sorted_correct = correct[order]
    n = len(y_true)
    cum_acc = np.cumsum(sorted_correct) / np.arange(1, n + 1)

    grid_cov = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    curve_cov: list[float] = []
    curve_acc: list[float] = []
    for cov in grid_cov:
        k = max(1, min(n, int(round(cov * n))))
        curve_cov.append(round(k / n, 3))
        curve_acc.append(round(float(cum_acc[k - 1]), 4))

    at_targets: dict[str, float] = {}
    for cov in target_coverages:
        k = max(1, min(n, int(round(cov * n))))
        at_targets[f"{int(round(cov * 100))}%"] = round(float(cum_acc[k - 1]), 4)

    return {
        "coverage": curve_cov,
        "accuracy": curve_acc,
        "accuracy_at_coverage": at_targets,
    }
