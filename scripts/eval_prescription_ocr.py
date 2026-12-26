"""Evaluate prescription-image OCR and brand matching against a labeled CSV.

Why this exists: measures medicine-level precision/recall, review-flag rate,
and items read per image using the exact same image preparation, OCR adapter,
and parser functions called by POST /api/prescription/parse.

Usage:
    python scripts/eval_prescription_ocr.py --images-dir tests/fixtures --labels tests/fixtures/labels.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.main import _validate_and_prepare_image
from api.ocr import run_ocr
from api.prescription_parser import parse_prescription_lines
from src.brand_mapper import BrandResolver


def _parse_label_list(raw: str) -> list[str]:
    return [part.strip() for part in (raw or "").split(";") if part.strip()]


def evaluate_folder(images_dir: Path, labels_csv: Path, out_csv: Path) -> None:
    if not labels_csv.exists():
        raise FileNotFoundError(f"Labels CSV not found: {labels_csv}")

    resolver = BrandResolver.from_config()

    rows_out: list[dict[str, object]] = []
    misread_items: list[dict[str, str]] = []

    total_tp = 0
    total_pred = 0
    total_true = 0
    total_items = 0
    total_needs_review = 0
    n_images = 0

    with labels_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"image_name", "medicines"}
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError(f"labels.csv must contain columns: {sorted(required)}")

        for row in reader:
            image_name = (row["image_name"] or "").strip()
            if not image_name:
                continue
            image_path = images_dir / image_name
            if not image_path.exists():
                raise FileNotFoundError(f"Image not found: {image_path}")

            true_brands = _parse_label_list(row["medicines"])
            true_norm = {b.lower(): b for b in true_brands}

            raw_bytes = image_path.read_bytes()
            prepared = _validate_and_prepare_image(raw_bytes)
            ocr_result = run_ocr(prepared)
            if ocr_result.engine == "none":
                raise RuntimeError(f"No OCR engine available: {'; '.join(ocr_result.errors)}")

            items = parse_prescription_lines(ocr_result.lines, resolver)
            n_images += 1
            total_items += len(items)
            total_needs_review += sum(1 for item in items if item["needs_review"])

            matched_brands = [
                item["best_match"]["brand"]
                for item in items
                if item.get("best_match") and item["best_match"].get("brand")
            ]
            matched_norm = {b.lower() for b in matched_brands}

            tp_keys = matched_norm & set(true_norm.keys())
            fp_brands = [b for b in matched_brands if b.lower() not in true_norm]
            fn_brands = [orig for k, orig in true_norm.items() if k not in matched_norm]

            tp = len(tp_keys)
            prec = tp / len(matched_norm) if matched_norm else 0.0
            rec = tp / len(true_norm) if true_norm else 0.0

            total_tp += tp
            total_pred += len(matched_norm)
            total_true += len(true_norm)

            for item in items:
                bm = item.get("best_match")
                bm_brand = bm["brand"] if bm else ""
                if not bm_brand or bm_brand.lower() not in true_norm:
                    misread_items.append(
                        {
                            "image": image_name,
                            "raw_text": item["raw_text"],
                            "cleaned_text": item["cleaned_text"],
                            "best_match": bm_brand or "(none)",
                            "confidence": item["confidence"],
                        }
                    )

            rows_out.append(
                {
                    "image_name": image_name,
                    "engine": ocr_result.engine,
                    "n_true": len(true_norm),
                    "n_items_read": len(items),
                    "n_matched": len(matched_norm),
                    "n_correct": tp,
                    "precision": f"{prec:.4f}",
                    "recall": f"{rec:.4f}",
                    "n_needs_review": sum(1 for item in items if item["needs_review"]),
                    "missed_true_brands": "; ".join(fn_brands),
                    "extra_or_wrong_matches": "; ".join(fp_brands),
                }
            )

    overall_precision = total_tp / total_pred if total_pred else 0.0
    overall_recall = total_tp / total_true if total_true else 0.0
    pct_needs_review = (100.0 * total_needs_review / total_items) if total_items else 0.0
    avg_items_per_image = (total_items / n_images) if n_images else 0.0

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "image_name",
        "engine",
        "n_true",
        "n_items_read",
        "n_matched",
        "n_correct",
        "precision",
        "recall",
        "n_needs_review",
        "missed_true_brands",
        "extra_or_wrong_matches",
    ]
    with out_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)

    print("=== Prescription OCR Evaluation Summary ===")
    print(f"Images evaluated:          {n_images}")
    print(f"Total true medicines:      {total_true}")
    print(f"Total items read:          {total_items}")
    print(f"Total matched (best):      {total_pred}")
    print(f"Total correct matches:     {total_tp}")
    print(f"Medicine-level precision:  {overall_precision:.4f} ({overall_precision * 100:.1f}%)")
    print(f"Medicine-level recall:     {overall_recall:.4f} ({overall_recall * 100:.1f}%)")
    print(f"Items marked needs_review: {total_needs_review}/{total_items} ({pct_needs_review:.1f}%)")
    print(f"Avg items read per image:  {avg_items_per_image:.2f}")
    print(f"Saved CSV report to:       {out_csv}")
    print("")
    print("=== Misread / Unmatched Items ===")
    if not misread_items:
        print("None")
    else:
        for m in misread_items:
            print(
                f"- {m['image']}: raw={m['raw_text']!r} | cleaned={m['cleaned_text']!r} "
                f"| best_match={m['best_match']!r} | confidence={m['confidence']}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate prescription OCR parsing pipeline.")
    parser.add_argument(
        "--images-dir",
        type=Path,
        default=PROJECT_ROOT / "tests" / "fixtures",
        help="Folder containing prescription images.",
    )
    parser.add_argument(
        "--labels",
        type=Path,
        default=PROJECT_ROOT / "tests" / "fixtures" / "labels.csv",
        help="CSV with columns image_name and medicines (semicolon-separated).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=PROJECT_ROOT / "reports" / "ocr_eval.csv",
        help="Output CSV path.",
    )
    args = parser.parse_args()
    evaluate_folder(args.images_dir, args.labels, args.out)


if __name__ == "__main__":
    main()
