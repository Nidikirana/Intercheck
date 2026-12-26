"""Stage 7: Baseline and proposed severity models for InterCheck.

Why this exists: implements all baseline models (majority class, drug-popularity,
logistic regression, random forest, gradient boosting) and the proposed
LightGBM + MLP ensemble on symmetric SMILES features, plus 3-class models for
macro-F1 evaluation.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

import numpy as np
from lightgbm import LGBMClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from src.splits import SeverityPair


@dataclass
class MajorityBaseline:
    """Predicts the global training Major rate and majority class."""

    global_major_rate: float
    majority_binary: int
    majority_multiclass: int

    @classmethod
    def fit(cls, train_pairs: list[SeverityPair]) -> "MajorityBaseline":
        n = len(train_pairs)
        major_rate = sum(p.y_binary for p in train_pairs) / n if n else 0.0
        cls_counts = Counter(p.y_multiclass for p in train_pairs)
        maj_multi = cls_counts.most_common(1)[0][0] if cls_counts else 1
        return cls(
            global_major_rate=major_rate,
            majority_binary=1 if major_rate >= 0.5 else 0,
            majority_multiclass=maj_multi,
        )

    def predict_proba_major(self, pairs: list[SeverityPair]) -> np.ndarray:
        return np.full(len(pairs), self.global_major_rate, dtype=np.float64)

    def predict_multiclass(self, pairs: list[SeverityPair]) -> np.ndarray:
        return np.full(len(pairs), self.majority_multiclass, dtype=np.int64)


@dataclass
class DrugPopularityBaseline:
    """Predicts Major probability from each drug's training Major rate.

    Unseen drugs (e.g., S1 unseen side or both sides in S2) fall back to the
    global training Major rate, making this the key cold-start benchmark.
    """

    drug_major_rate: dict[str, float]
    global_major_rate: float
    drug_class_probs: dict[str, np.ndarray]
    global_class_probs: np.ndarray

    @classmethod
    def fit(cls, train_pairs: list[SeverityPair], smoothing: float = 5.0) -> "DrugPopularityBaseline":
        n = len(train_pairs)
        global_major = sum(p.y_binary for p in train_pairs) / n if n else 0.0
        cls_counts = np.zeros(3, dtype=np.float64)
        drug_counts: dict[str, int] = defaultdict(int)
        drug_major: dict[str, int] = defaultdict(int)
        drug_cls: dict[str, np.ndarray] = defaultdict(lambda: np.zeros(3, dtype=np.float64))

        for p in train_pairs:
            cls_counts[p.y_multiclass] += 1.0
            for did in (p.drug_a, p.drug_b):
                drug_counts[did] += 1
                drug_major[did] += p.y_binary
                drug_cls[did][p.y_multiclass] += 1.0

        global_cls = cls_counts / max(cls_counts.sum(), 1.0)
        rates = {
            did: (drug_major[did] + smoothing * global_major) / (cnt + smoothing)
            for did, cnt in drug_counts.items()
        }
        cprobs = {
            did: (drug_cls[did] + smoothing * global_cls) / (cnt + smoothing)
            for did, cnt in drug_counts.items()
        }
        return cls(
            drug_major_rate=rates,
            global_major_rate=global_major,
            drug_class_probs=cprobs,
            global_class_probs=global_cls,
        )

    def predict_proba_major(self, pairs: list[SeverityPair]) -> np.ndarray:
        scores = np.empty(len(pairs), dtype=np.float64)
        for i, p in enumerate(pairs):
            ra = self.drug_major_rate.get(p.drug_a, self.global_major_rate)
            rb = self.drug_major_rate.get(p.drug_b, self.global_major_rate)
            scores[i] = 0.5 * (ra + rb)
        return scores

    def predict_multiclass(self, pairs: list[SeverityPair]) -> np.ndarray:
        preds = np.empty(len(pairs), dtype=np.int64)
        for i, p in enumerate(pairs):
            pa = self.drug_class_probs.get(p.drug_a, self.global_class_probs)
            pb = self.drug_class_probs.get(p.drug_b, self.global_class_probs)
            preds[i] = int(np.argmax(0.5 * (pa + pb)))
        return preds


def fit_logistic_regression(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_val: np.ndarray,
    y_val: np.ndarray,
    seed: int,
) -> tuple[StandardScaler, LogisticRegression, float]:
    """Tune C on validation AUPRC and return fitted scaler and logistic regression."""
    from sklearn.metrics import average_precision_score

    scaler = StandardScaler()
    x_tr_s = scaler.fit_transform(x_train)
    x_va_s = scaler.transform(x_val)

    best_score = -1.0
    best_model: LogisticRegression | None = None
    best_c = 1.0
    for c_val in (0.05, 0.25, 1.0):
        clf = LogisticRegression(C=c_val, max_iter=400, random_state=seed)
        clf.fit(x_tr_s, y_train)
        ap = float(average_precision_score(y_val, clf.predict_proba(x_va_s)[:, 1]))
        if ap > best_score:
            best_score = ap
            best_model = clf
            best_c = c_val
    assert best_model is not None
    return scaler, best_model, best_c


def fit_random_forest(
    x_train: np.ndarray,
    y_train: np.ndarray,
    seed: int,
) -> RandomForestClassifier:
    """Fit a bounded-depth Random Forest classifier."""
    clf = RandomForestClassifier(
        n_estimators=100,
        max_depth=14,
        min_samples_leaf=5,
        n_jobs=-1,
        random_state=seed,
    )
    clf.fit(x_train, y_train)
    return clf


def fit_lightgbm(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_val: np.ndarray,
    y_val: np.ndarray,
    seed: int,
) -> tuple[LGBMClassifier, int]:
    """Tune num_leaves on validation AUPRC and return fitted LightGBM classifier."""
    from sklearn.metrics import average_precision_score

    best_score = -1.0
    best_model: LGBMClassifier | None = None
    best_leaves = 31
    for n_leaves in (31, 63):
        clf = LGBMClassifier(
            n_estimators=250,
            learning_rate=0.06,
            num_leaves=n_leaves,
            subsample_for_bin=50000,
            colsample_bytree=0.8,
            subsample=0.8,
            random_state=seed,
            n_jobs=-1,
            verbose=-1,
        )
        clf.fit(x_train, y_train)
        ap = float(average_precision_score(y_val, clf.predict_proba(x_val)[:, 1]))
        if ap > best_score:
            best_score = ap
            best_model = clf
            best_leaves = n_leaves
    assert best_model is not None
    return best_model, best_leaves


def fit_xgboost(
    x_train: np.ndarray,
    y_train: np.ndarray,
    seed: int,
) -> XGBClassifier:
    """Fit a histogram-based XGBoost binary classifier."""
    clf = XGBClassifier(
        n_estimators=220,
        learning_rate=0.06,
        max_depth=6,
        subsample=0.8,
        colsample_bytree=0.8,
        tree_method="hist",
        eval_metric="logloss",
        random_state=seed,
        n_jobs=-1,
    )
    clf.fit(x_train, y_train)
    return clf


def fit_mlp(
    x_train: np.ndarray,
    y_train: np.ndarray,
    seed: int,
) -> tuple[StandardScaler, MLPClassifier]:
    """Fit a compact 2-layer MLP with early stopping on scaled features."""
    scaler = StandardScaler()
    x_tr_s = scaler.fit_transform(x_train)
    mlp = MLPClassifier(
        hidden_layer_sizes=(128, 64),
        alpha=1e-3,
        batch_size=512,
        learning_rate_init=1e-3,
        max_iter=18,
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=3,
        random_state=seed,
    )
    mlp.fit(x_tr_s, y_train)
    return scaler, mlp


def fit_multiclass_lightgbm(
    x_train: np.ndarray,
    y_train_multi: np.ndarray,
    seed: int,
) -> LGBMClassifier:
    """Fit 3-class LightGBM (Minor/Moderate/Major) for Macro-F1 evaluation."""
    clf = LGBMClassifier(
        objective="multiclass",
        num_class=3,
        n_estimators=220,
        learning_rate=0.06,
        num_leaves=31,
        colsample_bytree=0.8,
        subsample=0.8,
        class_weight="balanced",
        random_state=seed,
        n_jobs=-1,
        verbose=-1,
    )
    clf.fit(x_train, y_train_multi)
    return clf


def fit_multiclass_logreg(
    x_train: np.ndarray,
    y_train_multi: np.ndarray,
    seed: int,
) -> tuple[StandardScaler, LogisticRegression]:
    """Fit balanced 3-class Logistic Regression for Macro-F1 baseline."""
    scaler = StandardScaler()
    x_tr_s = scaler.fit_transform(x_train)
    clf = LogisticRegression(
        C=0.25,
        class_weight="balanced",
        max_iter=400,
        random_state=seed,
    )
    clf.fit(x_tr_s, y_train_multi)
    return scaler, clf


def tune_blend_weight(
    p_lgbm_val: np.ndarray,
    p_mlp_val: np.ndarray,
    y_val: np.ndarray,
) -> float:
    """Select LightGBM + MLP blend weight strictly on validation AUPRC."""
    from sklearn.metrics import average_precision_score

    best_w = 0.7
    best_ap = -1.0
    for w in (0.5, 0.6, 0.7, 0.8, 0.9):
        p = w * p_lgbm_val + (1.0 - w) * p_mlp_val
        ap = float(average_precision_score(y_val, p))
        if ap > best_ap:
            best_ap = ap
            best_w = w
    return best_w


def tune_binary_threshold(p_val: np.ndarray, y_val: np.ndarray) -> float:
    """Choose binary classification threshold on validation F1 for Major recall reporting."""
    from sklearn.metrics import f1_score

    best_t = 0.50
    best_f1 = -1.0
    for t in np.linspace(0.15, 0.65, 21):
        preds = (p_val >= t).astype(np.int64)
        score = float(f1_score(y_val, preds, zero_division=0))
        if score > best_f1:
            best_f1 = score
            best_t = float(t)
    return round(best_t, 4)


def compute_binary_metrics(
    y_true: np.ndarray,
    p_pred: np.ndarray,
    threshold: float = 0.50,
) -> dict[str, Any]:
    """Compute AUPRC, AUROC, and recall of Major class."""
    from sklearn.metrics import average_precision_score, recall_score, roc_auc_score

    y_hat = (p_pred >= threshold).astype(np.int64)
    has_both = len(np.unique(y_true)) > 1
    return {
        "auprc": round(float(average_precision_score(y_true, p_pred)), 4) if has_both else 0.0,
        "auroc": round(float(roc_auc_score(y_true, p_pred)), 4) if has_both else 0.5,
        "recall_major": round(float(recall_score(y_true, y_hat, zero_division=0)), 4),
    }
