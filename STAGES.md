# Stages (do one at a time; stop after each and wait for "continue")

## Stage 1 - Setup
Create config.yaml (paths, seeds, thresholds), README skeleton with the definitions and disclaimer from AGENTS.md. Verify rdkit, sklearn, xgboost/lightgbm, streamlit import.

## Stage 2 - Verify processed data
data/processed should already contain ddinter_pairs.csv, ddinter_drugs.csv, ingredient_match.csv, indian_ingredients.csv, pubchem_ddinter.csv, pubchem_indian.csv (made by scripts/). Load them and check counts against AGENTS.md (160,235 pairs, 1,939 drugs, severity counts). Report PubChem coverage: ok vs not_found for DDInter drugs and Indian ingredients. Do not change the scripts without telling me.

## Stage 3 - EDA
Save plots/tables: partners per drug (long tail), severity distribution, pairs by source file, drugs with few partners, Indian ingredient match coverage (top unmatched ingredients by product count), PubChem coverage. Write reports/eda.md.

## Stage 4 - Structures
Join PubChem SMILES to DDInter drugs. Standardise with RDKit (remove salts, keep largest fragment, canonicalise). List drugs with no valid structure (biologics, insulins, vaccines, herbal), report the count, and exclude them from structure-based modelling. Save data/processed/drugs_with_structure.csv.

## Stage 5 - Targets and drug-wise splits
- Build the severity dataset: pairs with severity Major/Moderate/Minor where both drugs have structures. Binary label Major vs rest, plus 3-class label.
- Drug-wise split: hold out test drugs (about 20%) and validation drugs (about 10%). S0 = both drugs seen in training (pair itself held out), S1 = one test drug, S2 = both test drugs. No test or validation drug appears in training.
- Near-duplicate control: remove unseen test drugs with Tanimoto similarity above 0.85 to any training drug; also keep results without the filter.
- Write pytest tests asserting no leakage and correct S0/S1/S2 definitions.

## Stage 6 - Features
Morgan fingerprints (radius 2, 2048 bits) and a few RDKit descriptors. Symmetric pair features (sum, absolute difference, elementwise product) so (A,B) and (B,A) are identical; add a symmetry test.

## Stage 7 - Models
Baselines: majority class; drug-popularity baseline (each drug's Major rate in training, global rate for unseen drugs); logistic regression; Random Forest; gradient boosting. Proposed: gradient boosting plus a small MLP on fingerprint features. Tune only on validation drugs. 3 seeds. Optional after this (ask me first): text-embedding branch, graph neural network.

## Stage 8 - Evaluation
Per split (S0, S1, S2, with and without near-duplicate filter): AUPRC and AUROC for Major vs rest, recall of Major, macro F1 (3-class), mean and std over seeds, S0-to-S2 gap. Key comparison: model vs drug-popularity baseline. Save tables and charts to reports/.

## Stage 9 - Calibration and abstention
Calibrate on validation (temperature scaling or isotonic). Report expected calibration error before/after and reliability diagrams. Choose abstention thresholds on validation only. Produce the risk-coverage curve and accuracy at 50/70/90 percent coverage per split.

## Stage 10 - Explanations
For a prediction: top 3 most similar known drugs (Tanimoto) that have a recorded interaction with the partner drug, and SHAP over fingerprint bits mapped to substructures where possible. Label as "hints, not proven mechanisms".

## Stage 11 - Indian brand-name layer
Brand name -> ingredients (salt_composition when present, else short_composition1/2) -> normalise with the norm_name function in scripts/clean_ddinter.py -> DDInter drug id. Fuzzy matching with rapidfuzz, always show matched ingredients for confirmation. Make a hand-check sheet of about 100 brands and compute mapping accuracy.

## Stage 12 - API (FastAPI)
Build api/ (FastAPI) that exactly matches the API contract in FRONTEND.md: GET /api/medicines/search, POST /api/check (brand -> ingredients -> DDInter pairs; Known pairs from DDInter with severity; for Not recorded pairs a calibrated hint or Unknown/abstain, never "safe"), GET /api/metrics (from saved result files). Enable CORS for http://localhost:5173. Add tests. The frontend is built separately in frontend/ following the stages in FRONTEND.md.

## Stage 13 - Wrap-up
README with setup, reproduction steps, results summary from saved files, and a Limitations section: missing interactions in DDInter files, unknown-severity pairs excluded, structure coverage, brand-mapping errors, weak unseen-drug performance, explanations are hints, data licences. Do not claim state-of-the-art performance.

## Optional stretch: hint model (recorded vs not recorded)
Only after Stage 9. Train recorded vs random unrecorded pairs, treat as weak (positive-unlabeled). Never present its output as evidence of safety or of no interaction.
