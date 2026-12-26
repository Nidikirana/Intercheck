"""Stages 7, 8, and 9: Train, evaluate across 3 seeds, calibrate, and save artifacts.

Why this exists: runs the full reproducible ML training and evaluation pipeline
across the 3 seeds in config.yaml, compares all models against the majority and
drug-popularity baselines across S0/S1/S2 splits, calibrates probabilities on
validation drugs only, chooses the abstention threshold on validation, and
exports metrics JSON/CSV, plots, and the inference bundle for FastAPI.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import f1_score

from src.calibration import (
    IsotonicCalibrator,
    TemperatureScaler,
    compute_ece_and_bins,
    compute_risk_coverage,
    select_abstention_threshold_on_val,
)
from src.config_utils import PROJECT_ROOT, load_config, resolve_project_path
from src.features import SmilesPairFeaturizer
from src.models import (
    DrugPopularityBaseline,
    MajorityBaseline,
    compute_binary_metrics,
    fit_lightgbm,
    fit_logistic_regression,
    fit_mlp,
    fit_multiclass_lightgbm,
    fit_multiclass_logreg,
    fit_random_forest,
    fit_xgboost,
    tune_binary_threshold,
    tune_blend_weight,
)
from src.splits import (
    build_drug_wise_split,
    load_eligible_drugs_and_pairs,
    summarize_split,
)


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _plot_s0_s1_s2_comparison(aggregated: list[dict[str, Any]], out_path: Path) -> None:
    """Plot AUPRC and AUROC across S0/S1/S2 for all evaluated models."""
    plt.rcParams.update({
        "figure.dpi": 150,
        "savefig.dpi": 180,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
    })
    splits = ["S0", "S1", "S2"]
    models = [m["name"] for m in aggregated]
    x = np.arange(len(models))
    width = 0.25
    colors = ["#0F766E", "#4F46E5", "#D97706"]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11.5, 8.2), sharex=True)
    for i, sp in enumerate(splits):
        auprcs = [m["AUPRC"][i] for m in aggregated]
        aurocs = [m["AUROC"][i] for m in aggregated]
        ax1.bar(x + (i - 1) * width, auprcs, width, label=sp, color=colors[i])
        ax2.bar(x + (i - 1) * width, aurocs, width, label=sp, color=colors[i])

    ax1.set_ylabel("AUPRC (Major vs rest)")
    ax1.set_title("Model Comparison Across S0 / S1 / S2 Splits (3-Seed Mean)")
    ax1.set_ylim(0, 1.0)
    ax1.legend(ncol=3, frameon=True)

    ax2.set_ylabel("AUROC (Major vs rest)")
    ax2.axhline(0.5, color="#94A3B8", linestyle="--", linewidth=1)
    ax2.set_ylim(0, 1.0)
    ax2.set_xticks(x)
    ax2.set_xticklabels(models, rotation=20, ha="right")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def _plot_reliability_diagram(calibration_payload: dict[str, Any], out_path: Path) -> None:
    """Plot reliability diagram before and after calibration."""
    plt.rcParams.update({
        "figure.dpi": 150,
        "savefig.dpi": 180,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
    })
    cal_curve = calibration_payload["calibration"]
    bins = cal_curve["bins"]
    before = cal_curve["before"]
    after = cal_curve["after"]

    fig, ax = plt.subplots(figsize=(6.8, 5.5))
    ax.plot([0, 1], [0, 1], "k--", linewidth=1.2, label="Perfect calibration")

    b_pts = [(x, y) for x, y in zip(bins, before) if y is not None]
    a_pts = [(x, y) for x, y in zip(bins, after) if y is not None]
    if b_pts:
        ax.plot(
            [p[0] for p in b_pts],
            [p[1] for p in b_pts],
            marker="o",
            color="#D97706",
            linewidth=2,
            label=f"Before calibration (ECE={calibration_payload['ece_overall']['before']:.4f})",
        )
    if a_pts:
        ax.plot(
            [p[0] for p in a_pts],
            [p[1] for p in a_pts],
            marker="s",
            color="#0F766E",
            linewidth=2,
            label=f"After {calibration_payload['method']} (ECE={calibration_payload['ece_overall']['after']:.4f})",
        )

    ax.set_xlabel("Predicted probability of Major severity")
    ax.set_ylabel("Observed Major fraction")
    ax.set_title("Reliability Diagram on Held-Out Test Splits")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.legend(frameon=True)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def _plot_risk_coverage(risk_cov: dict[str, Any], out_path: Path) -> None:
    """Plot selective-prediction accuracy vs coverage for S0, S1, and S2."""
    plt.rcParams.update({
        "figure.dpi": 150,
        "savefig.dpi": 180,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
    })
    colors = {"S0": "#0F766E", "S1": "#4F46E5", "S2": "#D97706"}
    fig, ax = plt.subplots(figsize=(7.6, 5.0))
    for sp in ("S0", "S1", "S2"):
        curve = risk_cov[sp]
        ax.plot(
            [c * 100.0 for c in curve["coverage"]],
            [a * 100.0 for a in curve["accuracy"]],
            marker="o",
            linewidth=2,
            color=colors[sp],
            label=sp,
        )
    ax.set_xlabel("Coverage (%) — fraction of non-abstained pairs")
    ax.set_ylabel("Accuracy on retained pairs (%)")
    ax.set_title("Risk-Coverage Curve (Abstaining on Low-Confidence Predictions)")
    ax.set_xlim(5, 105)
    ax.set_ylim(50, 100)
    ax.legend(frameon=True)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    """Run Stages 7, 8, and 9 across all 3 seeds and persist models & reports."""
    config = load_config()
    seeds: list[int] = list(config["seeds"])
    reports_dir = resolve_project_path(config["paths"]["reports"])
    figures_dir = reports_dir / "figures"
    models_dir = PROJECT_ROOT / "models"
    reports_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    drug_records, all_pairs = load_eligible_drugs_and_pairs()
    smiles_by_drug_id = {did: rec["pubchem_smiles"] for did, rec in drug_records.items()}
    name_by_drug_id = {did: rec["name"] for did, rec in drug_records.items()}

    model_order = [
        "Majority baseline",
        "Drug-popularity baseline",
        "Logistic Regression",
        "Random Forest",
        "LightGBM",
        "XGBoost",
        "MLP",
        "Proposed (LightGBM + MLP)",
    ]

    per_seed_rows: list[dict[str, Any]] = []
    split_summaries: list[dict[str, Any]] = []

    # Calibration data collected from the primary seed (seeds[0] = 42)
    primary_calibration_payload: dict[str, Any] = {}

    for seed_idx, seed in enumerate(seeds):
        print(f"=== Training & evaluating seed {seed} ({seed_idx + 1}/{len(seeds)}) ===")
        split = build_drug_wise_split(
            all_pairs,
            seed=seed,
            test_fraction=config["splits"]["test_drug_fraction"],
            val_fraction=config["splits"]["val_drug_fraction"],
        )
        split_summaries.append(summarize_split(split))

        featurizer = SmilesPairFeaturizer.fit(
            split.train_seen_drugs,
            smiles_by_drug_id,
            max_ngram_features=128,
        )
        drug_cache = featurizer.encode_drug_cache(smiles_by_drug_id)

        x_train = featurizer.featurize_pairs(split.train, drug_cache)
        y_train_bin = np.array([p.y_binary for p in split.train], dtype=np.int64)
        y_train_mul = np.array([p.y_multiclass for p in split.train], dtype=np.int64)

        val_all = split.val_s0 + split.val_s1 + split.val_s2
        x_val = featurizer.featurize_pairs(val_all, drug_cache)
        y_val_bin = np.array([p.y_binary for p in val_all], dtype=np.int64)

        test_splits = {
            "S0": split.test_s0,
            "S1": split.test_s1,
            "S2": split.test_s2,
        }
        x_tests = {sp: featurizer.featurize_pairs(plist, drug_cache) for sp, plist in test_splits.items()}
        y_tests_bin = {
            sp: np.array([p.y_binary for p in plist], dtype=np.int64) for sp, plist in test_splits.items()
        }
        y_tests_mul = {
            sp: np.array([p.y_multiclass for p in plist], dtype=np.int64) for sp, plist in test_splits.items()
        }

        # Baselines
        maj_model = MajorityBaseline.fit(split.train)
        pop_model = DrugPopularityBaseline.fit(split.train)

        # ML models (tuned strictly on validation drugs)
        lr_scaler, lr_model, best_c = fit_logistic_regression(x_train, y_train_bin, x_val, y_val_bin, seed)
        rf_model = fit_random_forest(x_train, y_train_bin, seed)
        lgbm_model, best_leaves = fit_lightgbm(x_train, y_train_bin, x_val, y_val_bin, seed)
        xgb_model = fit_xgboost(x_train, y_train_bin, seed)
        mlp_scaler, mlp_model = fit_mlp(x_train, y_train_bin, seed)

        p_lgbm_val = lgbm_model.predict_proba(x_val)[:, 1]
        p_mlp_val = mlp_model.predict_proba(mlp_scaler.transform(x_val))[:, 1]
        blend_w = tune_blend_weight(p_lgbm_val, p_mlp_val, y_val_bin)
        p_prop_val = blend_w * p_lgbm_val + (1.0 - blend_w) * p_mlp_val

        # Multiclass models for 3-class Macro F1
        lr_mul_scaler, lr_mul_model = fit_multiclass_logreg(x_train, y_train_mul, seed)
        lgbm_mul_model = fit_multiclass_lightgbm(x_train, y_train_mul, seed)

        # Tune decision threshold on validation F1 for Major recall comparison
        val_thresholds = {
            "Majority baseline": 0.50,
            "Drug-popularity baseline": tune_binary_threshold(pop_model.predict_proba_major(val_all), y_val_bin),
            "Logistic Regression": tune_binary_threshold(lr_model.predict_proba(lr_scaler.transform(x_val))[:, 1], y_val_bin),
            "Random Forest": tune_binary_threshold(rf_model.predict_proba(x_val)[:, 1], y_val_bin),
            "LightGBM": tune_binary_threshold(p_lgbm_val, y_val_bin),
            "XGBoost": tune_binary_threshold(xgb_model.predict_proba(x_val)[:, 1], y_val_bin),
            "MLP": tune_binary_threshold(p_mlp_val, y_val_bin),
            "Proposed (LightGBM + MLP)": tune_binary_threshold(p_prop_val, y_val_bin),
        }

        print(f"  Tuned on val -> LR C={best_c}, LGBM leaves={best_leaves}, blend_w={blend_w}")

        for sp in ("S0", "S1", "S2"):
            plist = test_splits[sp]
            x_te = x_tests[sp]
            y_bin = y_tests_bin[sp]
            y_mul = y_tests_mul[sp]

            p_lgbm = lgbm_model.predict_proba(x_te)[:, 1]
            p_mlp = mlp_model.predict_proba(mlp_scaler.transform(x_te))[:, 1]

            prob_map = {
                "Majority baseline": maj_model.predict_proba_major(plist),
                "Drug-popularity baseline": pop_model.predict_proba_major(plist),
                "Logistic Regression": lr_model.predict_proba(lr_scaler.transform(x_te))[:, 1],
                "Random Forest": rf_model.predict_proba(x_te)[:, 1],
                "LightGBM": p_lgbm,
                "XGBoost": xgb_model.predict_proba(x_te)[:, 1],
                "MLP": p_mlp,
                "Proposed (LightGBM + MLP)": blend_w * p_lgbm + (1.0 - blend_w) * p_mlp,
            }

            lgbm_mul_pred = lgbm_mul_model.predict(x_te)
            lr_mul_pred = lr_mul_model.predict(lr_mul_scaler.transform(x_te))
            multi_map = {
                "Majority baseline": maj_model.predict_multiclass(plist),
                "Drug-popularity baseline": pop_model.predict_multiclass(plist),
                "Logistic Regression": lr_mul_pred,
                "Random Forest": lgbm_mul_pred,
                "LightGBM": lgbm_mul_pred,
                "XGBoost": lgbm_mul_pred,
                "MLP": lgbm_mul_pred,
                "Proposed (LightGBM + MLP)": lgbm_mul_pred,
            }

            for mname in model_order:
                m_bin = compute_binary_metrics(y_bin, prob_map[mname], threshold=val_thresholds[mname])
                macro_f1 = round(float(f1_score(y_mul, multi_map[mname], average="macro", zero_division=0)), 4)
                per_seed_rows.append({
                    "seed": seed,
                    "split": sp,
                    "model": mname,
                    "n_pairs": len(plist),
                    "auprc": m_bin["auprc"],
                    "auroc": m_bin["auroc"],
                    "recall_major": m_bin["recall_major"],
                    "macro_f1": macro_f1,
                    "threshold": val_thresholds[mname],
                })

        # Stage 9 Calibration & Abstention on primary seed (seed == seeds[0])
        if seed_idx == 0:
            temp_cal = TemperatureScaler.fit(p_prop_val, y_val_bin)
            iso_cal = IsotonicCalibrator.fit(p_prop_val, y_val_bin)

            ece_val_raw, _, _, _, _ = compute_ece_and_bins(y_val_bin, p_prop_val)
            ece_val_temp, _, _, _, _ = compute_ece_and_bins(y_val_bin, temp_cal.predict(p_prop_val))
            ece_val_iso, _, _, _, _ = compute_ece_and_bins(y_val_bin, iso_cal.predict(p_prop_val))

            if ece_val_iso <= ece_val_temp:
                chosen_cal = iso_cal
                cal_method = "Isotonic regression"
            else:
                chosen_cal = temp_cal
                cal_method = "Temperature scaling"

            p_val_cal = chosen_cal.predict(p_prop_val)
            abstention_conf_min = select_abstention_threshold_on_val(p_val_cal, target_coverage=0.70)

            test_all_raw = []
            test_all_cal = []
            test_all_y = []
            ece_by_split: dict[str, Any] = {}
            risk_coverage_by_split: dict[str, Any] = {}
            risk_cov_rows: list[dict[str, Any]] = []

            for sp in ("S0", "S1", "S2"):
                x_te = x_tests[sp]
                y_te = y_tests_bin[sp]
                p_te_raw = blend_w * lgbm_model.predict_proba(x_te)[:, 1] + (1.0 - blend_w) * mlp_model.predict_proba(mlp_scaler.transform(x_te))[:, 1]
                p_te_cal = chosen_cal.predict(p_te_raw)

                ece_b, _, _, _, _ = compute_ece_and_bins(y_te, p_te_raw)
                ece_a, _, _, _, _ = compute_ece_and_bins(y_te, p_te_cal)
                ece_by_split[sp] = {"before": ece_b, "after": ece_a}

                rc = compute_risk_coverage(
                    y_te,
                    p_te_cal,
                    decision_threshold=0.50,
                    target_coverages=tuple(config["thresholds"]["target_coverages"]),
                )
                risk_coverage_by_split[sp] = {
                    "coverage": rc["coverage"],
                    "accuracy": rc["accuracy"],
                    "accuracy_at_coverage": rc["accuracy_at_coverage"],
                }
                for cov_val, acc_val in zip(rc["coverage"], rc["accuracy"]):
                    risk_cov_rows.append({
                        "split": sp,
                        "coverage": cov_val,
                        "accuracy": acc_val,
                    })

                test_all_raw.append(p_te_raw)
                test_all_cal.append(p_te_cal)
                test_all_y.append(y_te)

            all_raw_vec = np.concatenate(test_all_raw)
            all_cal_vec = np.concatenate(test_all_cal)
            all_y_vec = np.concatenate(test_all_y)

            ece_all_before, bins, obs_before, _, _ = compute_ece_and_bins(all_y_vec, all_raw_vec)
            ece_all_after, _, obs_after, _, bin_counts = compute_ece_and_bins(all_y_vec, all_cal_vec)

            primary_calibration_payload = {
                "seed": seed,
                "method": cal_method,
                "val_ece": {
                    "before": ece_val_raw,
                    "temperature_scaling": ece_val_temp,
                    "isotonic_regression": ece_val_iso,
                },
                "ece_overall": {"before": ece_all_before, "after": ece_all_after},
                "ece_by_split": ece_by_split,
                "abstention_confidence_min": abstention_conf_min,
                "calibration": {
                    "bins": bins,
                    "observed": bins,
                    "before": obs_before,
                    "after": obs_after,
                    "bin_counts": bin_counts,
                },
                "risk_coverage": risk_coverage_by_split,
            }

            _write_csv(reports_dir / "risk_coverage.csv", ["split", "coverage", "accuracy"], risk_cov_rows)
            (reports_dir / "calibration_summary.json").write_text(
                json.dumps(primary_calibration_payload, indent=2), encoding="utf-8"
            )
            _plot_reliability_diagram(primary_calibration_payload, figures_dir / "reliability_diagram.png")
            _plot_risk_coverage(risk_coverage_by_split, figures_dir / "risk_coverage_curve.png")

            # Save inference bundle for Stage 10 & Stage 12 FastAPI
            bundle = {
                "seed": seed,
                "feature_mode": featurizer.feature_mode,
                "featurizer": featurizer,
                "lgbm_model": lgbm_model,
                "mlp_scaler": mlp_scaler,
                "mlp_model": mlp_model,
                "blend_weight": blend_w,
                "calibrator": chosen_cal,
                "calibration_method": cal_method,
                "abstention_confidence_min": abstention_conf_min,
                "binary_threshold": val_thresholds["Proposed (LightGBM + MLP)"],
                "smiles_by_drug_id": smiles_by_drug_id,
                "name_by_drug_id": name_by_drug_id,
                "drug_cache": drug_cache,
            }
            joblib.dump(bundle, models_dir / "intercheck_bundle.joblib", compress=3)
            print(
                f"  Saved calibration ({cal_method}, ECE {ece_all_before:.4f} -> {ece_all_after:.4f}, "
                f"abstention_conf_min={abstention_conf_min}) and bundle."
            )

    # Aggregate 3-seed metrics
    _write_csv(
        reports_dir / "metrics_by_seed.csv",
        ["seed", "split", "model", "n_pairs", "auprc", "auroc", "recall_major", "macro_f1", "threshold"],
        per_seed_rows,
    )

    agg_rows: list[dict[str, Any]] = []
    api_models: list[dict[str, Any]] = []
    for mname in model_order:
        auprc_means: list[float] = []
        auprc_stds: list[float] = []
        auroc_means: list[float] = []
        auroc_stds: list[float] = []
        rec_means: list[float] = []
        f1_means: list[float] = []

        for sp in ("S0", "S1", "S2"):
            subset = [r for r in per_seed_rows if r["model"] == mname and r["split"] == sp]
            ap_vals = [r["auprc"] for r in subset]
            roc_vals = [r["auroc"] for r in subset]
            rec_vals = [r["recall_major"] for r in subset]
            f1_vals = [r["macro_f1"] for r in subset]

            ap_m, ap_s = round(float(np.mean(ap_vals)), 4), round(float(np.std(ap_vals)), 4)
            roc_m, roc_s = round(float(np.mean(roc_vals)), 4), round(float(np.std(roc_vals)), 4)
            rec_m, rec_s = round(float(np.mean(rec_vals)), 4), round(float(np.std(rec_vals)), 4)
            f1_m, f1_s = round(float(np.mean(f1_vals)), 4), round(float(np.std(f1_vals)), 4)

            auprc_means.append(ap_m)
            auprc_stds.append(ap_s)
            auroc_means.append(roc_m)
            auroc_stds.append(roc_s)
            rec_means.append(rec_m)
            f1_means.append(f1_m)

            agg_rows.append({
                "model": mname,
                "split": sp,
                "auprc_mean": ap_m,
                "auprc_std": ap_s,
                "auroc_mean": roc_m,
                "auroc_std": roc_s,
                "recall_major_mean": rec_m,
                "recall_major_std": rec_s,
                "macro_f1_mean": f1_m,
                "macro_f1_std": f1_s,
            })

        api_models.append({
            "name": mname,
            "AUPRC": auprc_means,
            "AUPRC_std": auprc_stds,
            "AUROC": auroc_means,
            "AUROC_std": auroc_stds,
            "recall_major": rec_means,
            "macro_f1": f1_means,
            "s0_to_s2_auprc_gap": round(auprc_means[0] - auprc_means[2], 4),
            "s0_to_s2_auroc_gap": round(auroc_means[0] - auroc_means[2], 4),
        })

    _write_csv(
        reports_dir / "metrics_aggregated.csv",
        [
            "model", "split", "auprc_mean", "auprc_std",
            "auroc_mean", "auroc_std", "recall_major_mean", "recall_major_std",
            "macro_f1_mean", "macro_f1_std",
        ],
        agg_rows,
    )

    metrics_summary = {
        "stage": "Stages 7-9 Evaluation & Calibration Summary",
        "seeds": seeds,
        "feature_mode": "smiles_char_ngram_v1_rdkit_blocked",
        "rdkit_blocked_notice": (
            "RDKit Morgan 2048-bit fingerprints, RDKit descriptors, and the >0.85 Tanimoto "
            "near-duplicate filter are blocked on Windows by Application Control. Models were "
            "trained on symmetric PubChem SMILES character n-gram + syntax features (without near-duplicate filter)."
        ),
        "near_duplicate_filter_status": "blocked_rdkit",
        "splits": ["S0", "S1", "S2"],
        "split_summaries": split_summaries,
        "models": api_models,
        "calibration": primary_calibration_payload["calibration"],
        "calibration_details": {
            "method": primary_calibration_payload["method"],
            "ece_overall": primary_calibration_payload["ece_overall"],
            "ece_by_split": primary_calibration_payload["ece_by_split"],
            "abstention_confidence_min": primary_calibration_payload["abstention_confidence_min"],
        },
        "risk_coverage": primary_calibration_payload["risk_coverage"],
    }
    (reports_dir / "metrics_summary.json").write_text(
        json.dumps(metrics_summary, indent=2), encoding="utf-8"
    )
    _plot_s0_s1_s2_comparison(api_models, figures_dir / "s0_s1_s2_comparison.png")

    print("\n=== 3-Seed Aggregated Results (S0 / S1 / S2) ===")
    for m in api_models:
        print(
            f"{m['name']:<26} | AUPRC={m['AUPRC']} (gap={m['s0_to_s2_auprc_gap']:+.4f}) "
            f"| AUROC={m['AUROC']} (gap={m['s0_to_s2_auroc_gap']:+.4f})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
