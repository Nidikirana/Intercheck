"""Build a unique ingredient list without pandas.

Usage:
    python scripts/extract_ingredients.py data/raw/updated_indian_medicine_data.csv data/processed/indian_ingredients.csv
"""
import csv
import os
import re
import sys
from collections import Counter


def strip_strength(text):
    text = re.sub(r"\(.*?\)", " ", str(text))
    return re.sub(r"\s+", " ", text).strip().lower()


def ingredients_for_row(row):
    salt = row.get("salt_composition", "")
    if salt and salt.strip():
        parts = salt.split("+")
    else:
        parts = [
            row.get(col, "")
            for col in ("short_composition1", "short_composition2")
            if row.get(col, "").strip()
        ]
    return [name for part in parts if (name := strip_strength(part))]


def main(src, dst):
    counts = Counter()
    product_count = 0
    has_salt = 0

    with open(src, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"salt_composition", "short_composition1", "short_composition2"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Input CSV is missing columns: {', '.join(sorted(missing))}")

        for row in reader:
            product_count += 1
            if row.get("salt_composition", "").strip():
                has_salt += 1
            counts.update(ingredients_for_row(row))

    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    # Match pandas value_counts(): highest frequency first.
    ordered = sorted(counts.items(), key=lambda item: item[1], reverse=True)
    with open(dst, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["ingredient", "n_products"])
        writer.writerows(ordered)

    print(f"{product_count} products -> {len(counts)} unique ingredient names, saved to {dst}")
    print(f"rows with full salt_composition: {has_salt}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(
            "Usage: python scripts/extract_ingredients.py INPUT.csv OUTPUT.csv"
        )
    main(sys.argv[1], sys.argv[2])
