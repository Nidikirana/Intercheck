"""Stage 11: Indian brand-name resolution and SQLite search index.

Why this exists: maps Indian brand names from data/raw/updated_indian_medicine_data.csv
to active ingredients (preferring salt_composition when present, else
short_composition1/2), normalizes them using norm_name from scripts/clean_ddinter.py,
matches to DDInter drug IDs (exact + rapidfuzz fallback), builds a fast read-only
SQLite index for API autocomplete, and evaluates a 100-brand verification sheet.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz, process

from src.config_utils import PROJECT_ROOT, load_config, resolve_project_path


def _load_clean_ddinter_norm_name():
    """Import norm_name directly from scripts/clean_ddinter.py."""
    script_path = PROJECT_ROOT / "scripts" / "clean_ddinter.py"
    spec = importlib.util.spec_from_file_location("clean_ddinter", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.norm_name


norm_name = _load_clean_ddinter_norm_name()


def strip_strength(text: str) -> str:
    """Remove parenthetical strength/dosage info and lowercase."""
    cleaned = re.sub(r"\(.*?\)", " ", str(text))
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def extract_ingredients_from_row(row: dict[str, str]) -> list[str]:
    """Use full salt_composition when present, else short_composition1/2."""
    salt = (row.get("salt_composition") or "").strip()
    if salt:
        parts = salt.split("+")
    else:
        parts = [
            (row.get(col) or "")
            for col in ("short_composition1", "short_composition2")
            if (row.get(col) or "").strip()
        ]
    return [name for part in parts if (name := strip_strength(part))]


class BrandResolver:
    """Maps Indian brand names and generic names to DDInter IDs and PubChem SMILES."""

    def __init__(
        self,
        sqlite_path: Path,
        ddinter_by_norm: dict[str, dict[str, Any]],
        pubchem_indian_smiles: dict[str, str],
        fuzzy_min_score: int = 80,
    ) -> None:
        self.sqlite_path = sqlite_path
        self.ddinter_by_norm = ddinter_by_norm
        self.ddinter_norm_keys = sorted(ddinter_by_norm.keys())
        self.pubchem_indian_smiles = pubchem_indian_smiles
        self.fuzzy_min_score = fuzzy_min_score

    @classmethod
    def from_config(cls, config_path: Path | None = None) -> "BrandResolver":
        """Build SQLite index if needed and initialize resolver."""
        config = load_config(config_path)
        paths_cfg = config["paths"]
        sqlite_path = resolve_project_path(paths_cfg["data_processed"]) / "indian_brands.sqlite"
        raw_csv = resolve_project_path(paths_cfg["indian_medicine_raw"])

        if not sqlite_path.exists():
            build_brand_sqlite_index(raw_csv, sqlite_path)

        struct_path = resolve_project_path(paths_cfg["drugs_with_structure"])
        ddinter_by_norm: dict[str, dict[str, Any]] = {}
        with struct_path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                nn = row["name_norm"]
                existing = ddinter_by_norm.get(nn)
                # Prefer entries with PubChem SMILES and higher partner count if duplicate norm_name
                score = (1 if row["has_pubchem_smiles"] == "true" else 0, int(row["n_partners"]))
                if existing is None or score > existing["_rank"]:
                    ddinter_by_norm[nn] = {
                        "drug_id": row["drug_id"],
                        "name": row["name"],
                        "name_norm": nn,
                        "has_structure": row["has_pubchem_smiles"] == "true",
                        "smiles": row["pubchem_smiles"],
                        "_rank": score,
                    }

        pubchem_indian_path = resolve_project_path(paths_cfg["pubchem_indian"])
        pubchem_indian_smiles: dict[str, str] = {}
        with pubchem_indian_path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("status") == "ok" and (row.get("smiles") or "").strip():
                    pubchem_indian_smiles[row["name"].strip().lower()] = row["smiles"].strip()

        fuzzy_min = int(config["thresholds"].get("fuzzy_match_min_score", 80))
        return cls(sqlite_path, ddinter_by_norm, pubchem_indian_smiles, fuzzy_min)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(f"file:{self.sqlite_path}?mode=ro", uri=True)

    def search_brands(self, query: str, limit: int = 12) -> list[dict[str, Any]]:
        """Search Indian brand names (prefix first, then substring, plus generic matches)."""
        q = query.strip().lower()
        if not q:
            return []

        results: list[dict[str, Any]] = []
        seen_brands: set[str] = set()

        with self._connect() as conn:
            cur = conn.cursor()
            # 1. Prefix match
            cur.execute(
                "SELECT brand, ingredients_json FROM brands WHERE brand_lower LIKE ? ORDER BY length(brand), brand LIMIT ?",
                (f"{q}%", limit),
            )
            for brand, ing_json in cur.fetchall():
                if brand not in seen_brands:
                    seen_brands.add(brand)
                    ings = [norm_name(x) for x in json.loads(ing_json)]
                    results.append({"brand": brand, "ingredients": ings})

            # 2. Substring match if fewer than limit
            if len(results) < limit:
                cur.execute(
                    "SELECT brand, ingredients_json FROM brands WHERE brand_lower LIKE ? ORDER BY length(brand), brand LIMIT ?",
                    (f"%{q}%", limit - len(results)),
                )
                for brand, ing_json in cur.fetchall():
                    if brand not in seen_brands:
                        seen_brands.add(brand)
                        ings = [norm_name(x) for x in json.loads(ing_json)]
                        results.append({"brand": brand, "ingredients": ings})

        # 3. Also surface matching generic DDInter ingredient names
        if len(results) < limit:
            for norm_k, info in self.ddinter_by_norm.items():
                if q in norm_k or q in info["name"].lower():
                    label = info["name"]
                    if label not in seen_brands:
                        seen_brands.add(label)
                        results.append({"brand": label, "ingredients": [norm_k]})
                        if len(results) >= limit:
                            break
        return results

    def lookup_brand_exact_or_fuzzy(self, name: str) -> tuple[str | None, list[str], float]:
        """Resolve a user-entered medicine name to (brand_match, ingredients, brand_confidence)."""
        q = name.strip()
        q_lower = q.lower()
        if not q:
            return None, [], 0.0

        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT brand, ingredients_json FROM brands WHERE brand_lower = ? LIMIT 1",
                (q_lower,),
            )
            row = cur.fetchone()
            if row:
                return row[0], json.loads(row[1]), 1.0

            # Prefix candidate lookup for fuzzy brand matching
            prefix = q_lower[:4]
            if len(prefix) >= 2:
                cur.execute(
                    "SELECT brand, ingredients_json FROM brands WHERE brand_lower LIKE ? LIMIT 200",
                    (f"{prefix}%",),
                )
                cands = cur.fetchall()
                if cands:
                    brand_names = [c[0] for c in cands]
                    best = process.extractOne(q, brand_names, scorer=fuzz.WRatio)
                    if best and best[1] >= self.fuzzy_min_score:
                        matched_brand = best[0]
                        for b, ing_json in cands:
                            if b == matched_brand:
                                return b, json.loads(ing_json), round(best[1] / 100.0, 2)

        # Fallback: treat user input directly as a generic ingredient (or comma/+ list)
        parts = [strip_strength(p) for p in re.split(r"[+,]", q) if strip_strength(p)]
        return None, parts if parts else [q_lower], 1.0

    def map_ingredient(self, raw_ingredient: str) -> dict[str, Any]:
        """Map one raw ingredient name to DDInter ID and PubChem SMILES."""
        cleaned = strip_strength(raw_ingredient)
        normed = norm_name(cleaned)

        # 1. Exact normalized match in DDInter
        if normed in self.ddinter_by_norm:
            info = self.ddinter_by_norm[normed]
            return {
                "name": normed,
                "raw_name": raw_ingredient,
                "ddinter_id": info["drug_id"],
                "ddinter_name": info["name"],
                "has_structure": info["has_structure"],
                "smiles": info["smiles"],
                "match_confidence": 1.0,
                "match_type": "exact",
            }

        # 2. Fuzzy match to DDInter normalized names
        best = process.extractOne(normed, self.ddinter_norm_keys, scorer=fuzz.WRatio)
        if best and best[1] >= self.fuzzy_min_score:
            matched_key, score, _ = best
            info = self.ddinter_by_norm[matched_key]
            return {
                "name": matched_key,
                "raw_name": raw_ingredient,
                "ddinter_id": info["drug_id"],
                "ddinter_name": info["name"],
                "has_structure": info["has_structure"],
                "smiles": info["smiles"],
                "match_confidence": round(score / 100.0, 2),
                "match_type": "fuzzy",
            }

        # 3. Unmatched in DDInter, check if verified PubChem SMILES exists in pubchem_indian.csv
        pub_smiles = (
            self.pubchem_indian_smiles.get(cleaned)
            or self.pubchem_indian_smiles.get(normed)
            or ""
        )
        return {
            "name": normed or cleaned,
            "raw_name": raw_ingredient,
            "ddinter_id": None,
            "ddinter_name": None,
            "has_structure": bool(pub_smiles),
            "smiles": pub_smiles,
            "match_confidence": 0.0,
            "match_type": "unmatched_ddinter",
        }

    def resolve_medicine(
        self,
        name: str,
        ingredients_override: list[str] | None = None,
    ) -> dict[str, Any]:
        """Resolve a medicine entry (or user-overridden ingredients) into mapped ingredients."""
        if ingredients_override is not None:
            brand_match = name
            raw_ingredients = [x for x in ingredients_override if x.strip()]
        else:
            brand_match, raw_ingredients, _ = self.lookup_brand_exact_or_fuzzy(name)

        mapped = [self.map_ingredient(ing) for ing in raw_ingredients]
        return {
            "input": name,
            "brand_match": brand_match,
            "ingredients": mapped,
        }


def build_brand_sqlite_index(raw_csv_path: Path, sqlite_path: Path) -> int:
    """Build a read-optimized SQLite lookup table from updated_indian_medicine_data.csv."""
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = sqlite_path.with_suffix(".sqlite.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    conn = sqlite3.connect(tmp_path)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE brands (
            id INTEGER PRIMARY KEY,
            brand TEXT NOT NULL,
            brand_lower TEXT NOT NULL,
            manufacturer TEXT,
            pack_size TEXT,
            ingredients_json TEXT NOT NULL
        )
        """
    )

    batch: list[tuple[str, str, str, str, str]] = []
    total = 0
    with raw_csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            brand = (row.get("name") or "").strip()
            if not brand:
                continue
            ings = extract_ingredients_from_row(row)
            batch.append((
                brand,
                brand.lower(),
                (row.get("manufacturer_name") or "").strip(),
                (row.get("pack_size_label") or "").strip(),
                json.dumps(ings),
            ))
            total += 1
            if len(batch) >= 10000:
                cur.executemany(
                    "INSERT INTO brands (brand, brand_lower, manufacturer, pack_size, ingredients_json) VALUES (?, ?, ?, ?, ?)",
                    batch,
                )
                batch.clear()

    if batch:
        cur.executemany(
            "INSERT INTO brands (brand, brand_lower, manufacturer, pack_size, ingredients_json) VALUES (?, ?, ?, ?, ?)",
            batch,
        )

    cur.execute("CREATE INDEX idx_brands_lower ON brands (brand_lower)")
    conn.commit()
    conn.close()
    if sqlite_path.exists():
        sqlite_path.unlink()
    tmp_path.rename(sqlite_path)
    return total


def build_hand_check_sheet(config_path: Path | None = None, sample_size: int = 100) -> dict[str, Any]:
    """Generate a 100-brand verification sheet and compute brand->DDInter mapping stats."""
    config = load_config(config_path)
    raw_csv = resolve_project_path(config["paths"]["indian_medicine_raw"])
    reports_dir = resolve_project_path(config["paths"]["reports"])
    reports_dir.mkdir(parents=True, exist_ok=True)

    resolver = BrandResolver.from_config(config_path)

    # Collect stratified sample: 30 with salt_composition (+), 70 regular products evenly spaced
    salt_rows: list[dict[str, str]] = []
    regular_rows: list[dict[str, str]] = []
    with raw_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        for idx, row in enumerate(csv.DictReader(handle)):
            if (row.get("salt_composition") or "").strip() and "+" in row["salt_composition"]:
                if len(salt_rows) < 30 and idx % 50 == 0:
                    salt_rows.append(row)
            elif idx % 3000 == 0 and len(regular_rows) < (sample_size - 30):
                regular_rows.append(row)
            if len(salt_rows) >= 30 and len(regular_rows) >= (sample_size - 30):
                break

    sample = (salt_rows + regular_rows)[:sample_size]
    sheet_rows: list[dict[str, Any]] = []
    n_brands_fully_mapped = 0
    n_brands_partial_or_full = 0
    total_ing_slots = 0
    exact_ing = 0
    fuzzy_ing = 0
    unmatched_ing = 0

    for row in sample:
        brand = row["name"].strip()
        resolved = resolver.resolve_medicine(brand)
        ings = resolved["ingredients"]
        total_ing_slots += len(ings)
        matched_here = 0
        for ing in ings:
            if ing["match_type"] == "exact":
                exact_ing += 1
                matched_here += 1
            elif ing["match_type"] == "fuzzy":
                fuzzy_ing += 1
                matched_here += 1
            else:
                unmatched_ing += 1

        if ings and matched_here == len(ings):
            n_brands_fully_mapped += 1
        if matched_here > 0:
            n_brands_partial_or_full += 1

        sheet_rows.append({
            "brand": brand,
            "source_composition": (row.get("salt_composition") or "").strip()
            or f"{row.get('short_composition1', '').strip()} + {row.get('short_composition2', '').strip()}".strip(" +"),
            "extracted_ingredients": "; ".join(i["raw_name"] for i in ings),
            "normalized_names": "; ".join(i["name"] for i in ings),
            "ddinter_ids": "; ".join(i["ddinter_id"] or "UNMATCHED" for i in ings),
            "match_types": "; ".join(i["match_type"] for i in ings),
            "min_confidence": min((i["match_confidence"] for i in ings), default=0.0),
            "all_ingredients_mapped": "true" if (ings and matched_here == len(ings)) else "false",
        })

    sheet_path = reports_dir / "brand_mapping_check_100.csv"
    with sheet_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "brand",
                "source_composition",
                "extracted_ingredients",
                "normalized_names",
                "ddinter_ids",
                "match_types",
                "min_confidence",
                "all_ingredients_mapped",
            ],
        )
        writer.writeheader()
        writer.writerows(sheet_rows)

    summary = {
        "stage": "Stage 11 - Indian Brand-Name Layer",
        "sqlite_index_path": str(resolver.sqlite_path),
        "sample_size": len(sheet_rows),
        "brands_fully_mapped_to_ddinter": n_brands_fully_mapped,
        "brands_partially_or_fully_mapped": n_brands_partial_or_full,
        "brand_full_mapping_rate_pct": round(100.0 * n_brands_fully_mapped / max(len(sheet_rows), 1), 2),
        "brand_any_mapping_rate_pct": round(100.0 * n_brands_partial_or_full / max(len(sheet_rows), 1), 2),
        "total_ingredient_slots": total_ing_slots,
        "exact_ddinter_matches": exact_ing,
        "fuzzy_ddinter_matches": fuzzy_ing,
        "unmatched_ddinter": unmatched_ing,
        "ingredient_mapping_rate_pct": round(100.0 * (exact_ing + fuzzy_ing) / max(total_ing_slots, 1), 2),
        "hand_check_csv": str(sheet_path),
    }
    (reports_dir / "stage11_brand_mapping.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary


def main() -> int:
    """Build SQLite brand index and run 100-brand verification."""
    summary = build_hand_check_sheet()
    print(
        f"Stage 11 complete: {summary['sample_size']} brands checked | "
        f"full={summary['brand_full_mapping_rate_pct']}% | "
        f"any={summary['brand_any_mapping_rate_pct']}% | "
        f"ingredients={summary['ingredient_mapping_rate_pct']}%"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
