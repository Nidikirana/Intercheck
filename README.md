# InterCheck: Cold-Start-Aware Drug Interaction Severity Prediction with Uncertainty Abstention and Indian Brand-Name Support

> **Disclaimer:** Research prototype. Not medical advice. A missing record or "no interaction predicted" NEVER means a combination is safe. Always consult a doctor or pharmacist.

## Project Summary

The user enters medicines (Indian brand names or generic names). The application maps them to active ingredients, looks up every ingredient pair in DDInter v1, and reports the recorded severity (**Known**). For pairs not recorded in DDInter, it provides a calibrated model **HINT** (`probability of Major severity`) or reports **Unknown** when uncertainty is high or structure data is missing.

## Definitions and Wording

- **Interaction:** A pair that may need medical attention. The source data cannot separate beneficial synergy from harm; this project describes recorded or predicted pairs as an *interaction that may need medical attention*.
- **Interaction probability / probability of Major severity:** Model-estimated probability for the positive class (`Major` vs `Moderate + Minor` among recorded severity classes).
- **Confidence:** Distance from the uncertain middle (`|p - 0.5|`).
- **Missing records:** `"No record found"` or `"no interaction predicted"` **NEVER** means safe. Many well-known interactions are absent from the DDInter v1 download files.

## Project Structure

- `config.yaml` — Paths, fixed random seeds (`[42, 123, 2024]`), target definitions, split parameters, and thresholds.
- `scripts/` — Phase 2 data preparation scripts (`extract_ingredients.py`, `clean_ddinter.py`, `pubchem_lookup.py`).
- `src/` — Modular verification, EDA, structure preparation, splits, symmetric SMILES featurization, training/evaluation, calibration, SHAP/SMILES explanation, and Indian brand resolution.
- `api/` — FastAPI service (`GET /api/medicines/search`, `POST /api/check`, `GET /api/metrics`, `GET /api/health`).
- `frontend/` — React + Vite + Tailwind + Recharts web UI (`Check Prescription`, `Evidence`, `About & Limitations`).
- `data/raw/` — Raw source datasets (not redistributed).
- `data/processed/` — Processed CSVs, SQLite brand search index (`indian_brands.sqlite`), and partial structure table (`drugs_with_structure.csv`).
- `models/` — Saved trained model & calibration bundle (`intercheck_bundle.joblib`).
- `reports/` — Verification JSONs, Stage 3 EDA (`reports/eda.md`), metrics CSV/JSONs, 100-brand verification sheet, and plots.
- `tests/` — Pytest suites covering EDA, Stage 4 partial structures, Stage 5 leak-free splits, Stage 6 feature symmetry, Stage 10–11 explanations/brand mapping, and Stage 12 FastAPI contracts.

## Setup and Running on a Fresh Laptop

### Prerequisites
- **Git**
- **Python 3.12** (recommended)
- **Node.js 18+** (includes `npm`)

### 1. Clone the Repository
```bash
git clone https://github.com/Nidikirana/Intercheck.git
cd Intercheck
```

### 2. Create a Python Virtual Environment & Install Dependencies
**Windows (PowerShell):**
```powershell
python -m venv .venv312
.\.venv312\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Download the Datasets (Not Included in GitHub)
Because the raw and processed datasets are excluded via `.gitignore`, place these two datasets locally before running the live backend:

1. **DDInter v1** (pharmacist-curated drug–drug interaction database): download the 8 ATC category CSV files (`ddinter_downloads_code_A.csv`, `B`, `D`, `H`, `L`, `P`, `R`, `V` — exact names, no `_1` copies) into:
   ```text
   data/raw/ddinter/
   ```
2. **Indian Medicine Dataset** (MIT licence): place `updated_indian_medicine_data.csv` into:
   ```text
   data/raw/updated_indian_medicine_data.csv
   ```
3. **PubChem SMILES** (`https://pubchem.ncbi.nlm.nih.gov`): automatically fetched by `scripts/pubchem_lookup.py` in Step 4 below.

### 4. One-Time Data Preparation
Run from the project root with your virtual environment activated:
```bash
python scripts/extract_ingredients.py data/raw/updated_indian_medicine_data.csv data/processed/indian_ingredients.csv
python scripts/clean_ddinter.py data/raw/ddinter data/processed data/processed/indian_ingredients.csv
# Expect: 160235 pairs, 1939 drugs, 952/1721 ingredients matched

python scripts/pubchem_lookup.py data/processed/ddinter_drugs.csv lookup_name data/processed/pubchem_ddinter.csv
python scripts/pubchem_lookup.py data/processed/indian_ingredients.csv ingredient data/processed/pubchem_indian.csv

python -m src.prepare_structures
python -m src.brand_mapper
```
*(Optional: verify datasets/environment or re-run EDA & training. The pre-trained model `models/intercheck_bundle.joblib` is already included in the repository, so retraining is not required just to run the app.)*
```bash
python -m src.verify_env
python -m src.verify_data
python -m src.run_eda
# Optional retraining (rebuilds models/intercheck_bundle.joblib and reports/)
python -m src.train_and_eval
```

### 5. Start the FastAPI Backend (`http://localhost:8000`)
From the project root (with your virtual environment activated):
```bash
uvicorn api.main:app --host 127.0.0.1 --port 8000
```

### 6. Start the React Frontend (`http://localhost:5173`)
Open a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser (or run `npm run build` for the production bundle in `frontend/dist/`).

### 7. Verify Tests & Content Safety Guardrail
```bash
# From the project root (with venv activated)
pytest -v tests

# From frontend/
npm run check:content
```

> **Note:** On the original Windows host, `rdkit` and `pandas` native DLLs were blocked by Windows Application Control, so `requirements.txt` and `src/` work cleanly using standard Python `csv` + NumPy without needing RDKit or pandas.

## Results Summary (Verified from `reports/`)

### Dataset & Stage 3–4 Coverage
- **DDInter v1:** `160,235` unique pairs (`Moderate: 96,675`, `Unknown: 29,813`, `Major: 26,914`, `Minor: 6,833`) across `1,939` drugs. Excluding `Unknown`, `130,422` pairs have known severity (`20.64%` `Major`).
- **Structure coverage (`drugs_with_structure.csv`):** `1,652/1,939` drugs (`85.20%`) have PubChem SMILES (`standardisation_status = pending_rdkit`, including `107` multi-fragment SMILES); `287` drugs lacking PubChem SMILES are excluded (`no_pubchem_structure`). Eligible modeling pairs: `103,989`.
- **Indian brand mapping (`stage11_brand_mapping.json`):** `952/1,721` unique normalized ingredient names match DDInter (`74.13%` of `367,010` mentions). On a 100-brand stratified check (`reports/brand_mapping_check_100.csv`), `81.0%` of brands mapped all ingredients to DDInter, `88.0%` mapped at least one ingredient, and `85.03%` of ingredient slots matched DDInter (`123` exact, `19` fuzzy).

### Model Evaluation Across 3 Seeds (`[42, 123, 2024]`, Symmetric PubChem SMILES n-gram + syntax features)
From `reports/metrics_summary.json` (mean over 3 seeds; unfiltered splits without near-duplicate Tanimoto control):

| Model | S0 AUPRC | S1 AUPRC | S2 AUPRC | S0→S2 AUPRC Gap | S0 AUROC | S1 AUROC | S2 AUROC |
|---|---:|---:|---:|---:|---:|---:|---:|
| Majority baseline | 0.2014 | 0.2011 | 0.1972 | +0.0042 | 0.5000 | 0.5000 | 0.5000 |
| Drug-popularity baseline | 0.7317 | 0.5153 | 0.1972 | +0.5345 | 0.9000 | 0.7911 | 0.5000 |
| Logistic Regression | 0.4953 | 0.3679 | 0.2752 | +0.2201 | 0.7770 | 0.6901 | 0.6070 |
| Random Forest | 0.7744 | 0.5764 | 0.3364 | +0.4380 | 0.9198 | 0.8202 | 0.6861 |
| LightGBM | 0.8356 | 0.5969 | 0.3401 | +0.4955 | 0.9452 | 0.8352 | 0.6869 |
| XGBoost | 0.7846 | 0.5661 | 0.3275 | +0.4571 | 0.9264 | 0.8189 | 0.6813 |
| MLP | 0.7679 | 0.5017 | 0.2876 | +0.4803 | 0.9175 | 0.7782 | 0.6274 |
| **Proposed (LightGBM + MLP)** | **0.8429** | **0.5989** | **0.3409** | +0.5020 | **0.9475** | **0.8356** | **0.6855** |

### Calibration & Abstention (`reports/calibration_summary.json`, Seed 42)
- **Validation-selected calibrator:** Isotonic regression (val ECE reduced `0.0216` → `0.00004`, vs temperature scaling `0.01608`).
- **Held-out test ECE:** Overall `0.0279` before → `0.0359` after (`S0`: `0.0431` → `0.0334`; `S1`: `0.0298` → `0.0359`; `S2`: `0.0743` → `0.0947`, reflecting slight validation-to-S2 shift under isotonic binning).
- **Validation abstention threshold (`70%` target val coverage):** `|p - 0.5| >= 0.3597`.
- **Accuracy at 50% / 70% / 90% coverage:**
  - `S0`: `99.17%` / `97.14%` / `94.61%`
  - `S1`: `95.60%` / `91.87%` / `87.51%`
  - `S2`: `89.86%` / `86.10%` / `81.75%`

## Limitations

1. **Windows Application Control blocks RDKit & pandas DLLs (`rdBase`, `np_datetime`):** On this native Windows host, RDKit chemical standardization (salt removal, largest-fragment selection, RDKit canonical SMILES, RDKit valence checks), Morgan 2048-bit fingerprints, RDKit physicochemical descriptors, the `> 0.85` Tanimoto near-duplicate filter, RDKit Tanimoto analog scoring, and RDKit substructure bit drawings could not be executed. Models use symmetric PubChem SMILES character n-gram + syntax features (`smiles_char_ngram_v1_rdkit_blocked`), and explanations use LightGBM SHAP + SMILES 3-gram Jaccard similarity.
2. **Incomplete DDInter v1 coverage:** Many well-known clinical interactions (e.g., `sertraline + tramadol`, `digoxin + amiodarone`, `lithium + haloperidol`) are absent from the DDInter v1 CSVs. An unrecorded pair is **not** evidence of no interaction or safety.
3. **Excluded `Unknown` severity pairs:** `29,813` DDInter pairs with `Level = Unknown` are excluded from severity model training and evaluation.
4. **Structure coverage:** `287/1,939` DDInter drugs lack PubChem SMILES (vaccines, biologics, immunoglobulins, herbal extracts, polymers) and receive `Unknown` (abstained) for unrecorded pairs.
5. **Brand-mapping gaps:** Some Indian products contain ingredients absent from DDInter (e.g., `aceclofenac`, `domperidone`) or non-standard naming; the UI always shows resolved ingredients and match confidence for user confirmation.
6. **Weak unseen-drug (S2) performance:** Predictive performance drops substantially from S0 (`AUPRC 0.8429`) to S2 (`AUPRC 0.3409`), and explanations are statistical **hints, not proven mechanisms**. Do not claim state-of-the-art clinical performance.
7. **Data licences:** DDInter v1 (academic/research reference), Indian Medicine Dataset (MIT licence), PubChem (NCBI public domain). Research prototype only.
