"""Clean DDInter CSV downloads and optionally match Indian ingredients.

Uses only Python's standard library (no pandas or numpy).
"""
import csv
import glob
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

SALT_WORDS = (
    r"hydrochloride|hcl|sodium|potassium|calcium|maleate|oxalate|succinate|tartrate|"
    r"fumarate|besylate|mesylate|medoxomil|proxetil|axetil|acetate|sulphate|sulfate|"
    r"phosphate|citrate|bromide|nitrate|dihydrate|monohydrate|trihydrate|hydrobromide|"
    r"dipropionate|valerate|propionate|bitartrate|tosylate|cilexetil|pivoxil"
)
SYNONYMS = {
    "paracetamol": "acetaminophen", "amoxycillin": "amoxicillin",
    "salbutamol": "albuterol", "levosalbutamol": "levalbuterol",
    "adrenaline": "epinephrine", "noradrenaline": "norepinephrine",
    "frusemide": "furosemide", "rifampicin": "rifampin",
    "cefalexin": "cephalexin", "lignocaine": "lidocaine",
    "glibenclamide": "glyburide", "tazobactum": "tazobactam",
    "ethinyloestradiol": "ethinylestradiol", "pethidine": "meperidine",
}


def norm_name(value):
    value = re.sub(r"\(.*?\)", " ", str(value).lower())
    value = re.sub(rf"\b({SALT_WORDS})\b", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return SYNONYMS.get(value, value)


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def write_csv(path, fieldnames, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def load_ddinter(folder):
    paths = sorted(glob.glob(os.path.join(folder, "ddinter_downloads_code_*.csv")))
    if not paths:
        raise FileNotFoundError(f"No DDInter CSV files found in {folder}")

    rows = []
    required = {"DDInterID_A", "Drug_A", "DDInterID_B", "Drug_B", "Level"}
    for path in paths:
        letter = os.path.basename(path)[-5]
        for row in read_csv(path):
            missing = required - set(row)
            if missing:
                raise ValueError(
                    f"{os.path.basename(path)} is missing columns: {', '.join(sorted(missing))}"
                )
            row["source_file"] = letter
            rows.append(row)
    return rows


def main(folder, out, indian=None):
    os.makedirs(out, exist_ok=True)
    raw = load_ddinter(folder)

    pairs_by_key = {}
    source_files = defaultdict(set)
    levels = defaultdict(set)

    for row in raw:
        key = "||".join(sorted([row["DDInterID_A"], row["DDInterID_B"]]))
        source_files[key].add(row["source_file"])
        levels[key].add(row["Level"])
        if key not in pairs_by_key:
            pairs_by_key[key] = row

    n_conflict = sum(1 for values in levels.values() if len(values) > 1)
    pairs = []
    for key, original in pairs_by_key.items():
        pairs.append({
            "pair_key": key,
            "DDInterID_A": original["DDInterID_A"],
            "Drug_A": original["Drug_A"],
            "DDInterID_B": original["DDInterID_B"],
            "Drug_B": original["Drug_B"],
            "Level": original["Level"],
            "source_files": "".join(sorted(source_files[key])),
        })

    write_csv(
        os.path.join(out, "ddinter_pairs.csv"),
        ["pair_key", "DDInterID_A", "Drug_A", "DDInterID_B", "Drug_B", "Level", "source_files"],
        pairs,
    )

    partner_counts = Counter()
    drug_names = {}
    for pair in pairs:
        for drug_id_col, drug_name_col in (("DDInterID_A", "Drug_A"), ("DDInterID_B", "Drug_B")):
            drug_id = pair[drug_id_col]
            drug_name = pair[drug_name_col]
            partner_counts[(drug_id, drug_name)] += 1
            drug_names[(drug_id, drug_name)] = drug_name

    drugs = []
    for (drug_id, name), count in sorted(partner_counts.items()):
        lookup_name = re.sub(r"\(.*?\)", " ", name)
        lookup_name = re.sub(r"\s+", " ", lookup_name).strip()
        drugs.append({
            "drug_id": drug_id,
            "name": name,
            "n_partners": count,
            "name_norm": norm_name(name),
            "lookup_name": lookup_name,
        })

    write_csv(
        os.path.join(out, "ddinter_drugs.csv"),
        ["drug_id", "name", "n_partners", "name_norm", "lookup_name"],
        drugs,
    )

    degrees = [row["n_partners"] for row in drugs]
    median = statistics.median(degrees) if degrees else 0
    low_degree = sum(1 for degree in degrees if degree <= 5)
    print(
        f"raw rows: {len(raw)}   unique unordered pairs: {len(pairs)}   "
        f"duplicates removed: {len(raw) - len(pairs)}"
    )
    print(f"pairs with conflicting severity across files: {n_conflict}")
    severity_counts = Counter(row["Level"] for row in pairs)
    print("severity:", dict(severity_counts))
    print(
        f"drugs: {len(drugs)}   median partners/drug: {median:.0f}   "
        f"drugs with <=5 partners: {low_degree}"
    )

    if indian:
        ingredient_rows = read_csv(indian)
        lookup = {row["name_norm"]: row["drug_id"] for row in drugs}
        matched_count = 0
        total_mentions = 0
        for row in ingredient_rows:
            row["ingredient_norm"] = norm_name(row["ingredient"])
            row["ddinter_id"] = lookup.get(row["ingredient_norm"], "")
            if row["ddinter_id"]:
                matched_count += 1
                total_mentions += int(row["n_products"])
        write_csv(
            os.path.join(out, "ingredient_match.csv"),
            list(ingredient_rows[0].keys()) if ingredient_rows else
            ["ingredient", "n_products", "ingredient_norm", "ddinter_id"],
            ingredient_rows,
        )
        all_mentions = sum(int(row["n_products"]) for row in ingredient_rows)
        pct = (100 * total_mentions / all_mentions) if all_mentions else 0
        print(
            f"Indian ingredients matched to DDInter: {matched_count}/{len(ingredient_rows)} names, "
            f"{pct:.1f}% of product-ingredient mentions"
        )


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit(
            "Usage: python scripts/clean_ddinter.py INPUT_FOLDER OUTPUT_FOLDER [INDIAN_INGREDIENTS.csv]"
        )
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else None)
