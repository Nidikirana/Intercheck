# Prescription Upload Feature — Report Notes

> **Disclaimer:** Research prototype. Not medical advice. Extracted names may be wrong — please confirm every medicine against your prescription and ask a doctor or pharmacist.

## What the feature does
The **Upload prescription photo** feature lets a user upload a JPEG or PNG photo of a prescription (or take a photo on a phone) directly on the InterCheck Check page. The backend reads the text from the image, cleans out headers, patient/doctor details, and dosing/timing instructions, and matches each remaining line against our Indian medicine brand list. Instead of automatically running an interaction check on unverified text, it shows a **“Medicines we found”** review panel where each row displays the text read from the photo, the closest brand match, its active ingredients, a confidence label (**High**, **Medium**, or **Low** with icon and text), up to three alternatives, an **Edit** search box, and a checkbox. Items marked `needs_review` start unchecked with the label **“Please check this one”**. After the user checks and confirms their medicines, clicking **“Add selected medicines”** adds them to the existing **Confirm active ingredients** step and interaction checker.

## How it works
1. **Upload and validation (`POST /api/prescription/parse`):** Accepts `multipart/form-data` with field `file`. Files are checked by content using Pillow (JPEG or PNG only), limited to **8 MB**, rejected if blank/unreadable or smaller than 32 px, EXIF-transposed, and downscaled so the longest side is at most **2000 px**.
2. **Local OCR adapter (`api/ocr.py`):** Tries engines in order and uses the first that imports and runs on the host machine:
   - `rapidocr_onnxruntime` (used on this Windows machine)
   - `pytesseract` (if installed and the `tesseract` binary is on `PATH`)
   - Opt-in cloud/LLM vision OCR (disabled by default; gated by `INTERCHECK_ENABLE_CLOUD_OCR=1` with an explicit warning that the image leaves the machine)
3. **Line filtering and cleanup (`api/prescription_parser.py`):** Pure, unit-testable functions split OCR output into lines, drop clinic/hospital headers, patient/doctor lines, dates, addresses, and phone numbers, strip prefixes (`Tab.`, `Cap.`, `Syp`, `Inj`, `Rx`), strip dose/frequency/timing text (`1-0-1`, `OD`, `BD`, `TDS`, `SOS`, `x 5 days`, `after food`), and strip strengths with units (`500 mg`, `10 ml`) while keeping bare brand numbers (`650`, `625`).
4. **Brand matching (reused `src/brand_mapper.py`):** Calls the existing `BrandResolver` (`lookup_brand_exact_or_fuzzy` and `search_brands`) to return the closest brand match plus up to 3 alternatives, scored `0.0–1.0`:
   - **High** (`score >= 0.90`, `needs_review: false`)
   - **Medium** (`0.75 <= score < 0.90`, `needs_review: true`)
   - **Low** (`score < 0.75`, `needs_review: true`)
5. **Frontend review flow (`frontend/src/components/PrescriptionUpload.jsx`):** Shows the notice *“We read your prescription automatically and may have made mistakes. Please check every medicine name before continuing. Doses and timings are not used.”* All user-facing text lives in `frontend/src/content/copy.ts`. When the backend API is unreachable, the UI falls back to `frontend/mock/prescriptionParse.json` (`"_mock": true`) and displays a **“Demo data”** badge.

## Privacy handling
- **In-memory processing only:** Uploaded images are read into memory (`BytesIO`) and converted directly to an in-memory NumPy array for OCR. No prescription image or OCR text is written to disk or temporary files, and OCR text is not logged.
- **No browser storage:** The thumbnail preview uses a temporary `URL.createObjectURL(file)` reference that is revoked when the photo is removed or the component unmounts. Nothing is saved in `localStorage` or `IndexedDB`.
- **Metadata exclusion:** Lines matching clinic headers, patient names, doctor details, ages, dates, addresses, and phone numbers are filtered out before matching and are not returned in API items.
- **Local-first OCR:** Cloud OCR is OFF by default and cannot run unless explicitly enabled via an environment variable, in which case the API adds a warning stating that the image may leave the machine.

## Limitations
- **Handwriting:** Local typed-text OCR (`rapidocr_onnxruntime`) is designed primarily for printed text and is expected to struggle heavily with cursive or rushed physician handwriting.
- **Blurry photos:** Low-resolution, dim, skewed, or blurry photos reduce OCR quality; the API rejects blank/very low-contrast images, but partially blurred photos can still produce garbled text.
- **Brand names missing from our list:** Matching is limited to the 253,973 Indian brand entries indexed from `updated_indian_medicine_data.csv` plus DDInter generic names. Newer or regional brands may return no close match and must be edited or entered manually.
- **No dose checking:** Doses, quantities, routes, and timings are intentionally stripped and not returned or analysed. Interaction checking operates strictly on active ingredients.
- **OCR may misread:** Even on clean typed images, OCR can drop spaces or merge tokens (for example, `2.Tab.Dolo650SOSafterfood` or `ExampleCareHospital`), causing missed matches or occasional header lines passing the filter. All extracted items require human confirmation before checking.
- **PDF uploads skipped:** Only JPEG and PNG are supported in this build; PyMuPDF was not installed.

## How it was evaluated
Evaluation uses `scripts/eval_prescription_ocr.py`, which takes an image folder and a `labels.csv` (`image_name,medicines`, semicolon-separated) and runs the **exact same** `_validate_and_prepare_image`, `run_ocr`, `parse_prescription_lines`, and `BrandResolver` code used by `POST /api/prescription/parse`. Results are written to `reports/ocr_eval.csv`.

### Synthetic demo run (`tests/fixtures/`, 3 typed Pillow images)
- Images evaluated: `3` (`prescription_1.png`, `prescription_2.jpg`, `prescription_3.png`)
- Total true medicines: `8`
- Total items read: `8`
- Total matched (`best_match`): `2`
- Total correct matches: `2`
- Medicine-level precision: `1.0000` (`100.0%`)
- Medicine-level recall: `0.2500` (`25.0%`)
- Items marked `needs_review`: `6/8` (`75.0%`)
- Average items read per image: `2.67`
- **Misread / unmatched items observed (`reports/ocr_eval.csv`):**
  - `prescription_1.png`: `'2.Tab.Dolo650SOSafterfood'` (dropped spaces by OCR), `'3.Cap.Pan 40 OD before food'` (`'Cap.Pan 40'` not stripped because no space after dot)
  - `prescription_2.jpg`: `'ExampleCareHospital'` (dropped spaces bypassed header filter), `'1.Tab.Azithral500TabletODx3days'`, `'2.Tab.Zerodol-PTabletBDafterfood'`
  - `prescription_3.png`: `'3.Tab.Augmentin 625 Duo Tablet BDx 5 days'` (dropped spaces)

### Evaluation on your own sample prescriptions (fill in after running)
Run:
```powershell
python scripts/eval_prescription_ocr.py --images-dir <your_folder> --labels <your_labels.csv> --out reports/ocr_eval.csv
```
- Images evaluated: `[ADD NUMBER]`
- Printed vs. handwritten count: `[ADD BREAKDOWN]`
- Total true medicines: `[ADD NUMBER]`
- Medicine-level precision: `[ADD VALUE]`
- Medicine-level recall: `[ADD VALUE]`
- Items marked `needs_review`: `[ADD X/Y (Z%)]`
- Average items read per image: `[ADD VALUE]`
- Common misreads observed: `[ADD NOTES]`
