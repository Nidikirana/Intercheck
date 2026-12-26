# InterCheck — Stage 4 Structure Preparation Report (Partial)

> **Environment Limitation:** RDKit is blocked by Windows Application Control (`rdBase` DLL block) in `.venv312`. This partial Stage 4 joins PubChem SMILES verbatim and marks chemical standardisation honestly as `pending_rdkit`.

## Summary Counts

- **Total DDInter drugs:** 1,939
- **With PubChem SMILES (`standardisation_status = pending_rdkit`):** 1,652 (85.20%)
- **Excluded — no PubChem SMILES (`no_pubchem_structure`):** 287 (14.80%)
- **Multi-fragment PubChem SMILES (`.`, awaiting RDKit SaltRemover/LargestFragmentChooser):** 107

## Completed vs Blocked Requirements

- **Completed:** Join PubChem SMILES to DDInter drugs; identify/exclude drugs without PubChem SMILES; flag multi-fragment SMILES; save `data/processed/drugs_with_structure.csv` with `canonical_smiles` left empty.
- **Blocked (requires RDKit):** Salt removal, largest-fragment selection, RDKit sanitization/valence checks, and RDKit canonical SMILES generation.

## Top Excluded Drugs (No PubChem SMILES, by DDInter Partners)

| Drug ID | Name | Partners | PubChem Status |
|---|---|---:|---|
| DDInter856 | Heparin | 612 | not_found |
| DDInter228 | Brentuximab vedotin | 463 | not_found |
| DDInter38 | Aldesleukin | 447 | not_found |
| DDInter1717 | Sucralfate | 413 | not_found |
| DDInter1699 | Somatotropin | 405 | not_found |
| DDInter127 | Asparaginase Escherichia coli | 395 | not_found |
| DDInter1404 | Pegaspargase | 378 | not_found |
| DDInter1487 | Polyethylene glycol (3350 with electrolytes) | 374 | not_found |
| DDInter1344 | Opium | 369 | not_found |
| DDInter923 | Infliximab | 366 | not_found |
| DDInter342 | Certolizumab pegol | 354 | not_found |
| DDInter27 | Adalimumab | 353 | not_found |
| DDInter687 | Etanercept | 352 | not_found |
| DDInter837 | Golimumab | 352 | not_found |
| DDInter1907 | Ustekinumab | 333 | not_found |
