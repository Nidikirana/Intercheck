# Morning steps
1. Copy the 8 ddinter_downloads_code_*.csv files (exact names, no _1 copies) into data/raw/ddinter/ and updated_indian_medicine_data.csv into data/raw/.
2. PowerShell in this folder:
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
3. python scripts/extract_ingredients.py data/raw/updated_indian_medicine_data.csv data/processed/indian_ingredients.csv
4. python scripts/clean_ddinter.py data/raw/ddinter data/processed data/processed/indian_ingredients.csv
   Expect: 160235 pairs, 1939 drugs, 952/1721 ingredients matched.
5. python scripts/pubchem_lookup.py data/processed/ddinter_drugs.csv lookup_name data/processed/pubchem_ddinter.csv
   python scripts/pubchem_lookup.py data/processed/indian_ingredients.csv ingredient data/processed/pubchem_indian.csv
6. Open this folder in Antigravity (Open Folder) and use the prompts in PROMPTS.md.
   (Or use OpenCode: Read AGENTS.md and @STAGES.md. Do Stage 1 and Stage 2 only.)
