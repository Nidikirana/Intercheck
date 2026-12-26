"""Look up chemical SMILES on PubChem without pandas or requests.

Usage:
    python scripts/pubchem_lookup.py INPUT.csv COLUMN OUTPUT.csv

The output is resumable: existing names in OUTPUT.csv are skipped.
"""
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = (
    "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
    "{name}/property/CanonicalSMILES,IsomericSMILES/JSON"
)
DELAY = 0.3
TIMEOUT = 30


def fetch(name):
    """Return (status, CID, SMILES) for one name."""
    url = BASE.format(name=urllib.parse.quote(name, safe=""))
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "InterCheck-project/1.0 (PubChem lookup)"},
    )

    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                payload = json.loads(response.read().decode("utf-8"))

            properties = payload.get("PropertyTable", {}).get("Properties", [])
            if not properties:
                return "not_found", "", ""
            item = properties[0]
            smiles = (
                item.get("SMILES")
                or item.get("IsomericSMILES")
                or item.get("ConnectivitySMILES")
                or item.get("CanonicalSMILES")
                or ""
            )
            if not smiles:
                return "no_smiles", item.get("CID", ""), ""
            return "ok", item.get("CID", ""), smiles

        except urllib.error.HTTPError as error:
            if error.code == 404:
                return "not_found", "", ""
            if error.code in (429, 503):
                time.sleep(5 * (attempt + 1))
                continue
            return f"http_{error.code}", "", ""
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            time.sleep(2 * (attempt + 1))

    return "failed", "", ""


def read_rows(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def save_rows(path, rows):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["name", "status", "cid", "smiles"])
        writer.writeheader()
        writer.writerows(rows)


def main(src, column, dst):
    source_rows = read_rows(src)
    if not source_rows:
        names = []
    else:
        if column not in source_rows[0]:
            raise ValueError(
                f"Column '{column}' not found in {src}. "
                f"Available columns: {', '.join(source_rows[0].keys())}"
            )
        names = list(dict.fromkeys(
            str(row.get(column, "")).strip()
            for row in source_rows
            if str(row.get(column, "")).strip()
        ))

    try:
        existing_rows = read_rows(dst)
    except FileNotFoundError:
        existing_rows = []

    seen = {row.get("name", "") for row in existing_rows}
    rows = existing_rows[:]
    todo = [name for name in names if name not in seen]

    print(f"{len(names)} names, {len(seen)} already done, {len(todo)} to do")

    for index, name in enumerate(todo, 1):
        status, cid, smiles = fetch(name)
        rows.append({
            "name": name,
            "status": status,
            "cid": str(cid) if cid else "",
            "smiles": smiles or "",
        })
        time.sleep(DELAY)

        if index % 50 == 0:
            save_rows(dst, rows)
            print(f"  {index}/{len(todo)} done")

    save_rows(dst, rows)

    counts = {}
    for row in rows:
        status = row.get("status", "")
        counts[status] = counts.get(status, 0) + 1
    print(counts)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(
            "Usage: python scripts/pubchem_lookup.py INPUT.csv COLUMN OUTPUT.csv"
        )
    main(sys.argv[1], sys.argv[2], sys.argv[3])
