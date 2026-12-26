# InterCheck — Stage 3 Exploratory Data Analysis (EDA)

> **Disclaimer:** Research prototype, not medical advice. `"No record found"` or `"no interaction predicted"` NEVER means a combination is safe. An interaction here means a pair that may need medical attention.

## 1. Partners per Drug (Long-Tail Degree Distribution)

- **DDInter drugs:** 1,939 unique drug IDs, 320,470 total drug-partner endpoints (160,235 unique unordered pairs).
- **Degree distribution:** min = 1, P25 = 43, **median = 125**, mean = 165.28 (SD = 158.72), P75 = 237, P90 = 374, P95 = 476, max = 910.
- **Hub concentration:** The top 10% highest-degree drugs (194 drugs) account for **31.63%** of all partner connections.

![Partners per drug long tail](eda/figures/partners_long_tail.png)

Top 10 highest-degree drugs (full top 25 in [top_degree_drugs.csv](eda/tables/top_degree_drugs.csv)):

| Rank | Drug ID | Name | Partners |
|---:|---|---|---:|
| 1 | DDInter513 | Dexamethasone | 910 |
| 2 | DDInter1735 | Tacrolimus | 866 |
| 3 | DDInter1951 | Warfarin | 864 |
| 4 | DDInter1533 | Promethazine | 832 |
| 5 | DDInter393 | Clarithromycin | 822 |
| 6 | DDInter458 | Cyclosporine | 816 |
| 7 | DDInter1515 | Prednisone | 805 |
| 8 | DDInter1789 | Thalidomide | 785 |
| 9 | DDInter743 | Fluconazole | 783 |
| 10 | DDInter1174 | Methotrexate | 781 |

## 2. Severity Distribution

- **Total unique pairs:** 160,235
- **Known-severity pairs (excluding `Unknown`):** 130,422 (81.39%)
- **Binary target balance (Major vs Moderate+Minor among known-severity pairs):** 26,914 Major (**20.64%**) vs 103,508 Moderate+Minor (79.36%).

| Severity | Pairs | % of All Pairs | % of Known Severity |
|---|---:|---:|---:|
| Major | 26,914 | 16.80% | 20.64% |
| Moderate | 96,675 | 60.33% | 74.12% |
| Minor | 6,833 | 4.26% | 5.24% |
| Unknown | 29,813 | 18.61% | — |

![Severity distribution](eda/figures/severity_distribution.png)

## 3. Pairs by Source File (`ddinter_downloads_code_*.csv`)

- **Unique pairs:** 160,235; sum of per-file memberships: 222,383 (pairs frequently appear across multiple ATC-letter files).

| Source File | Pairs Present | Exclusive | Shared | % of Unique Pairs | Major | Moderate | Minor | Unknown |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 56,367 | 30,224 | 26,143 | 35.18% | 4,906 | 33,057 | 3,637 | 14,767 |
| B | 15,140 | 7,422 | 7,718 | 9.45% | 2,739 | 7,359 | 800 | 4,242 |
| D | 25,681 | 6,616 | 19,065 | 16.03% | 2,314 | 13,519 | 2,015 | 7,833 |
| H | 11,727 | 3,377 | 8,350 | 7.32% | 1,203 | 7,051 | 707 | 2,766 |
| L | 65,389 | 47,974 | 17,415 | 40.81% | 15,915 | 39,985 | 2,076 | 7,413 |
| P | 5,492 | 2,474 | 3,018 | 3.43% | 1,278 | 3,270 | 278 | 666 |
| R | 30,563 | 13,717 | 16,846 | 19.07% | 2,617 | 19,675 | 1,138 | 7,133 |
| V | 12,024 | 4,605 | 7,419 | 7.50% | 2,924 | 6,451 | 287 | 2,362 |

Multi-file overlap breakdown (full combinations in [source_file_combinations.csv](eda/tables/source_file_combinations.csv)):

| Source Files Containing Pair | Unique Pairs | % of Pairs |
|---:|---:|---:|
| 1 | 116,409 | 72.65% |
| 2 | 32,783 | 20.46% |
| 3 | 5,467 | 3.41% |
| 4 | 4,028 | 2.51% |
| 5 | 1,393 | 0.87% |
| 6 | 155 | 0.10% |

![Pairs by source file](eda/figures/pairs_by_source_file.png)

## 4. Drugs with Few Partners

- **Drugs with exactly 1 partner:** 61 (3.15%)
- **Drugs with <= 2 partners:** 94 (4.85%)
- **Drugs with <= 5 partners:** 164 (8.46%)
- **Drugs with <= 10 partners:** 217 (11.19%)
- **Drugs with <= 20 partners:** 315 (16.25%)

Full list of drugs with <= 5 partners is saved in [drugs_few_partners_le5.csv](eda/tables/drugs_few_partners_le5.csv).

![Drugs with few partners](eda/figures/drugs_few_partners.png)

## 5. Indian Ingredient Match Coverage

- **Unique ingredient names:** 952/1,721 matched to DDInter (**55.32%**); 769 unmatched (44.68%).
- **Product-ingredient mentions:** 272,075/367,010 covered (**74.13%**); 94,935 unmatched (25.87%).
- **Structure availability for unmatched Indian ingredients:** 537/769 unmatched ingredient names have `ok` SMILES in `pubchem_indian.csv`, accounting for 86,907/94,935 unmatched mentions (**91.54%**). This highlights both brand-normalization opportunities (Stage 11) and cold-start structure prediction value.

Top 15 unmatched Indian ingredients by product count (top 50 in [top_unmatched_indian_ingredients.csv](eda/tables/top_unmatched_indian_ingredients.csv)):

| Rank | Ingredient | Normalized Name | Products | % All Mentions | PubChem Status |
|---:|---|---|---:|---:|---|
| 1 | aceclofenac | aceclofenac | 9,126 | 2.49% | ok |
| 2 | domperidone | domperidone | 9,019 | 2.46% | ok |
| 3 | methylcobalamin | methylcobalamin | 4,060 | 1.11% | ok |
| 4 | sulbactam | sulbactam | 3,858 | 1.05% | ok |
| 5 | ambroxol | ambroxol | 3,462 | 0.94% | ok |
| 6 | nimesulide | nimesulide | 3,393 | 0.92% | ok |
| 7 | ornidazole | ornidazole | 3,362 | 0.92% | ok |
| 8 | guaifenesin | guaifenesin | 2,371 | 0.65% | ok |
| 9 | thiocolchicoside | thiocolchicoside | 2,131 | 0.58% | ok |
| 10 | tazobactum | tazobactam | 2,113 | 0.58% | ok |
| 11 | etoricoxib | etoricoxib | 2,003 | 0.55% | ok |
| 12 | serratiopeptidase | serratiopeptidase | 1,876 | 0.51% | ok |
| 13 | levosulpiride | levosulpiride | 1,760 | 0.48% | ok |
| 14 | lactobacillus | lactobacillus | 1,493 | 0.41% | not_found |
| 15 | nandrolone decanoate | nandrolone decanoate | 1,478 | 0.40% | ok |

![Indian ingredient coverage](eda/figures/indian_ingredient_coverage.png)

## 6. PubChem Coverage

| Dataset | Total | `ok` (SMILES) | `not_found` | Other (`failed`) | `ok` % |
|---|---:|---:|---:|---:|---:|
| pubchem_ddinter_lookup | 1,806 | 1,532 | 272 | 2 | 84.83% |
| ddinter_drugs_joined | 1,939 | 1,652 | 284 | 3 | 85.20% |
| pubchem_indian_lookup | 1,721 | 1,419 | 302 | 0 | 82.45% |

- **Pre-RDKit pair coverage (both drugs `ok` in PubChem):** 132,703/160,235 all pairs (**82.82%**); 103,989/130,422 known-severity pairs (**79.73%**).
- Top DDInter drugs without PubChem SMILES (commonly biologics, vaccines, or mixtures; full top 30 in [top_ddinter_no_pubchem_smiles.csv](eda/tables/top_ddinter_no_pubchem_smiles.csv)) will be standardized and filtered in Stage 4.

![PubChem coverage](eda/figures/pubchem_coverage.png)

## Notes on Environment & Next Stage

- Stage 3 EDA was executed using Python's standard library `csv`, `NumPy`, and `Matplotlib` (because `pandas` and `rdkit` DLLs are currently blocked by Windows Application Control in `.venv312`).
- Stage 4 (RDKit SMILES standardization, salt removal, and structure filtering) will require an environment where RDKit can load (e.g., WSL2 or Linux Docker container).
