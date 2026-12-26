# InterCheck frontend brief and API contract

Build in frontend/ only (React + Vite + Tailwind + Recharts). Use the mock API in frontend/mock/ first, then switch to the real FastAPI backend (api/) by changing one base-URL setting. Follow the wording rules in AGENTS.md exactly.

## Look and feel
- Clean, calm, trustworthy medical-tech style. Light theme by default plus a dark-mode toggle. Font: Inter. Rounded cards, soft shadows, generous spacing, subtle motion (no flashy animation).
- Accent: teal or indigo. Severity badges: Major = red, Moderate = amber, Minor = blue, Unknown = grey. "Not recorded" = neutral grey. "Model hint" = purple with a dashed border. NEVER use green or a check mark for "no record found" or "no interaction predicted" (it must not look like "safe").
- Never rely on colour alone: every badge has a text label and an icon. Meet WCAG AA contrast. Keyboard accessible. Mobile responsive.
- A slim disclaimer banner is always visible on every page: "Research prototype. Not medical advice. A missing record does not mean a combination is safe. Ask a doctor or pharmacist."
- Never use the words "safe", "dangerous" or "bad". Use "interaction that may need medical attention".

## Pages
1. **Check prescription (home).**
   - Search box with autocomplete for Indian brand names and generic names (GET /api/medicines/search). Selected medicines appear as removable chips.
   - Step 2 "Confirm ingredients": for each medicine show the matched ingredients with an edit/remove control and a "match confidence" hint. The user can correct a wrong match.
   - Button "Check interactions".
   - Results: a summary line (for example "6 pairs checked: 2 recorded, 3 not recorded, 1 unknown") and one card per ingredient pair, sorted by severity. Each card shows the two ingredient names, a status badge (Known / Not recorded - model hint / Unknown), severity badge for Known pairs, a probability bar for hints (label: "Probability of Major severity, hint only"), and the source ("DDInter v1"). A "Why?" drawer shows the 3 most similar known drugs (with similarity score and the recorded severity with the partner) and the top chemical features, labelled "hints, not proven mechanisms".
   - Empty, loading and error states with helpful text.
2. **Evidence (model results).** Charts from GET /api/metrics: S0/S1/S2 comparison bars (AUPRC, AUROC, recall of Major) for each model including the drug-popularity baseline; reliability (calibration) diagram; risk-coverage curve; a small table of the S0-to-S2 gap. Short plain-language captions under each chart.
3. **About and limitations.** Data sources (DDInter v1, Indian Medicine Dataset with MIT licence, PubChem), what the audit found (many known interactions are missing from the DDInter files), how to read Known vs hint vs Unknown, the research-prototype disclaimer, and a short "how it works" diagram.

## API contract (backend must match; mock must match)
GET /api/medicines/search?q=aug  ->
[{"brand": "Augmentin 625 Duo Tablet", "ingredients": ["amoxicillin", "clavulanic acid"]}]

POST /api/check
request: {"medicines": [{"name": "Augmentin 625 Duo Tablet", "ingredients_override": null}]}
response:
{
  "disclaimer": "Research prototype. Not medical advice. A missing record does not mean a combination is safe.",
  "matched": [{"input": "Augmentin 625 Duo Tablet", "brand_match": "Augmentin 625 Duo Tablet",
               "ingredients": [{"name": "amoxicillin", "ddinter_id": "DDInter...", "has_structure": true, "match_confidence": 0.98}]}],
  "pairs": [{
    "a": "warfarin", "b": "acetylsalicylic acid",
    "status": "known",              // "known" | "hint" | "unknown"
    "severity": "Major",            // "Major" | "Moderate" | "Minor" | "Unknown" | null
    "source": "DDInter v1",         // null for hints
    "probability_major": null,      // 0..1 for hints, else null
    "abstained": false,             // true when the model chose to say Unknown
    "explanation": null,            // for hints: {"similar_drugs":[{"name","tanimoto","partner_severity"}], "top_features":[{"label","effect"}]}
    "note": "Recorded in DDInter v1."
  }]
}

GET /api/metrics ->
{"splits": ["S0","S1","S2"],
 "models": [{"name": "Drug-popularity baseline", "AUPRC": [..3 numbers..], "AUROC": [..], "recall_major": [..]}, ...],
 "calibration": {"bins": [...], "observed": [...], "before": [...], "after": [...]},
 "risk_coverage": {"S0": {"coverage": [...], "accuracy": [...]}, "S1": {...}, "S2": {...}}}

POST /api/prescription/parse
request: multipart/form-data with field "file" (JPEG or PNG, max 8 MB; processed in memory only)
response:
{
  "disclaimer": "Research prototype. Not medical advice. Extracted names may be wrong — please confirm every medicine against your prescription and ask a doctor or pharmacist.",
  "engine": "rapidocr",             // "rapidocr" | "tesseract" | "cloud" | "none"
  "items": [{
    "raw_text": "...",
    "cleaned_text": "...",
    "best_match": {"brand": "Augmentin 625 Duo Tablet", "ingredients": ["amoxicillin", "clavulanic acid"], "score": 0.95}, // or null
    "alternatives": [{"brand": "...", "ingredients": ["..."], "score": 0.86}], // up to 3
    "confidence": "high",           // "high" (>=0.90) | "medium" (0.75..0.90) | "low" (<0.75)
    "needs_review": false           // true for medium and low
  }],
  "warnings": ["..."]
}
Notes: never returns patient names, doctor details, doses, or timings. Errors return clear HTTP 4xx/503 plain-language messages.

## Mock data rules
- Put mock responses in frontend/mock/ and mark every file with "_mock": true. Mock numbers are placeholders and must be visibly labelled "Demo data" in the UI until the real API is connected.
- Real recorded examples you may use for "known" pairs (from DDInter): warfarin + acetylsalicylic acid (Major), ibuprofen + acetylsalicylic acid (Major), ketorolac + ibuprofen (Major), amlodipine + simvastatin (Major), azithromycin + erythromycin (Moderate). Brand example from the Indian Medicine Dataset: Augmentin 625 Duo Tablet = amoxycillin + clavulanic acid.
- For "hint" examples, make up clearly fake placeholder ingredient names and numbers, flagged as demo data.

## Frontend stages
F1 scaffold Vite + React + Tailwind, design tokens, layout with disclaimer banner and dark mode, mock API layer. F2 Check page with search, chips, confirm step, results cards, "Why?" drawer. F3 Evidence page with charts. F4 About page, accessibility pass, responsive pass, empty/loading/error states. F5 switch to the real API, test end to end with 5 sample prescriptions. After each stage: run it, open it in the browser, test it, and show screenshots.
