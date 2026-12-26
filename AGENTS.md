# InterCheck: Cold-Start-Aware Drug Interaction Severity Prediction with Uncertainty Abstention and Indian Brand-Name Support

Student ML mini project. You are my pair-programmer. The build plan is in STAGES.md.

## Working rules (follow strictly)
- Work in the numbered stages in STAGES.md. Complete ONE stage, run it, show me the output, then STOP and wait for me to say "continue".
- Never fabricate data, numbers, metrics or citations. If a file, column or library function is missing or uncertain, say so and tell me what to check. Check current library docs before writing API calls.
- Keep code modular in src/. Notebooks only for exploration. Add docstrings and a short comment on why each step exists.
- Reproducible: fixed seeds (run 3 seeds), config.yaml, results saved as CSV/JSON in reports/.
- If something would take much longer than expected, propose a simpler version instead of silently skipping it.
- Do not redistribute raw datasets. I am on Windows: use pathlib and PowerShell-friendly commands.

## Project summary
The user enters medicines (Indian brand names or generic names). The app maps them to active ingredients, looks every ingredient pair up in DDInter, and shows the recorded severity (Known). For pairs not recorded, it shows a model HINT with a calibrated probability, or says Unknown. Research prototype, not medical advice.

## Data (already downloaded by me; scripts in scripts/ produce data/processed/)
- DDInter v1: 8 CSVs ddinter_downloads_code_*.csv in data/raw/ddinter/. Columns: DDInterID_A, Drug_A, DDInterID_B, Drug_B, Level (Major/Moderate/Minor/Unknown). Same pair appears in several files; scripts/clean_ddinter.py deduplicates to 160,235 unique pairs (Moderate 96,675; Unknown 29,813; Major 26,914; Minor 6,833) and 1,939 drugs.
- Indian Medicine Dataset: data/raw/updated_indian_medicine_data.csv (253,973 medicines; short_composition1/2 hold max 2 ingredients; salt_composition has the full list for only 7,488 rows). scripts/extract_ingredients.py builds indian_ingredients.csv (1,721 names).
- Structures: PubChem via scripts/pubchem_lookup.py (max 5 requests/second; results in data/processed/pubchem_ddinter.csv and pubchem_indian.csv with columns name,status,cid,smiles).
- AUDIT FINDING: many well-known interactions are missing from the DDInter files (e.g. sertraline+tramadol, digoxin+amiodarone, lithium+haloperidol). So "not in DDInter" is NOT "no interaction".

## Targets
- PRIMARY: severity among recorded interactions. Headline = Major vs (Moderate+Minor) binary; secondary = 3-class. Exclude severity "Unknown" from severity training.
- SECONDARY (stretch): recorded vs not recorded, used only for the "hint" on unrecorded pairs; always label it weak.
- Never treat unrecorded pairs as safe or as confirmed negatives.

## Definitions and wording (keep exact in code comments, UI text, README)
- "Interaction" means a pair that may need medical attention. The data cannot separate beneficial synergy from harm. Never say "dangerous" or "bad"; say "interaction that may need medical attention".
- Show "interaction probability" / "probability of Major severity" (positive class). "Confidence" = distance from the uncertain middle.
- "No record found" or "no interaction predicted" NEVER means safe.
- Show the research-prototype disclaimer prominently in the UI and README.

## Tech stack
Python 3.10+, pandas, numpy, scikit-learn, xgboost/lightgbm, rdkit, requests, rapidfuzz, shap, matplotlib, fastapi, uvicorn, pydantic, pyyaml, pytest. Optional: sentence-transformers.
Frontend: React + Vite + Tailwind + Recharts in frontend/, talking to a FastAPI backend in api/. The API contract and design brief are in FRONTEND.md. Backend/ML work stays in src/, scripts/, api/. Frontend work stays in frontend/. Do not edit across those boundaries without asking me.

## Fallback order if time runs short (drop first to last)
graph neural network, text embeddings, hint model for unrecorded pairs, explanation-by-analogy view. Core that must remain: structure features, honest S0/S1/S2 severity evaluation, calibration with abstention, Indian brand-name check.
