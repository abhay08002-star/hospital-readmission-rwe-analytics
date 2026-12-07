# Hospital Readmission RWE & HEOR Analytics

**Business question:** *Which patient and hospital factors drive 30-day hospital readmission among diabetic patients, and where should hospital leadership focus targeted post-discharge interventions?*

An end-to-end Real-World Evidence (RWE) / Health Economics & Outcomes Research (HEOR) portfolio project: SQL epidemiology -> Python & R statistical modelling -> Excel/VBA tooling -> Tableau dashboard -> client-style consulting deck. Built to mirror the day-to-day toolkit of a Decision Analytics (RWD/RWE/HEOR) associate role: SQL, Python, R, Excel + VBA, Tableau, and executive storytelling.

> Results below were generated from the real public UCI dataset.

## Data and attribution
This project uses the **public UCI "Diabetes 130-US hospitals for years 1999-2008" dataset** (Strack et al., 2014; UCI Machine Learning Repository, id 296, https://archive.ics.uci.edu/dataset/296; licence CC BY 4.0): 101,766 de-identified inpatient encounters from 130 US hospitals.
*Strack B, DeShazo JP, Gennings C, et al. Impact of HbA1c measurement on hospital readmission rates: analysis of 70,000 clinical database patient records. BioMed Research International, 2014.*

`src/01_load_data.py` loads the real data via `ucimlrepo`, falls back to the direct UCI ZIP URL, and **only if both fail (offline)** generates a clearly-labelled synthetic stand-in. The source used for this build is recorded in `outputs/data_provenance.json`: **`UCI ML Repository via ucimlrepo (id=296)`**.

## Key findings (this build; n = 69,970 unique patients)
- **Baseline:** 6,277 patients (9.0%) were readmitted within 30 days of the index discharge.
- **Top independent risk-increasing factors:**

| Driver | aOR | 95% CI | p |
|---|---|---|---|
| Discharge to: Post-acute facility (vs Home) | 2.17 | 2.01-2.33 | <0.001 |
| Discharge to: Other (vs Home) | 1.67 | 1.52-1.84 | <0.001 |
| Prior inpatient visits (per visit) | 1.41 | 1.36-1.45 | <0.001 |
| On diabetes medication | 1.26 | 1.17-1.35 | <0.001 |
| Discharge to: Home health (vs Home) | 1.24 | 1.14-1.35 | <0.001 |
| Prior emergency visits (per visit) | 1.13 | 1.07-1.18 | <0.001 |

- **Discrimination (5-fold stratified CV):** ROC-AUC **0.638** (SD 0.008); PR-AUC 0.152 against 0.090 prevalence. This is a moderately informative triage score, not an individual prognosis tool.
- **Where to focus (out-of-fold risk tiers):**

| Tier | % cohort | Readmit rate % | Lift | % of readmits |
|---|---|---|---|---|
| Tier 1 - High (top 10%) | 10.0 | 18.0 | 2.01 | 20.1 |
| Tier 2 - Elevated (next 20%) | 20.0 | 12.4 | 1.39 | 27.8 |
| Tier 3 - Moderate (next 30%) | 30.0 | 8.3 | 0.93 | 27.9 |
| Tier 4 - Low (bottom 40%) | 40.0 | 5.4 | 0.61 | 24.2 |

- **Illustrative ROI per 10,000 discharges** (assumptions: $15,200/readmission, $400/enrolled patient, 15% relative risk reduction - **all editable, none empirical**):

| Strategy | Enrolled/10k | Avoided | Net savings $ | ROI x | Break-even $/pt |
|---|---|---|---|---|---|
| Enrol through Tier 1 | 1000 | 27.0 | 10902 | 1.03 | 411 |
| Enrol through Tier 2 | 3000 | 64.4 | -221461 | 0.82 | 326 |
| Enrol through Tier 3 | 6000 | 101.9 | -850565 | 0.65 | 258 |
| Enrol through Tier 4 | 10000 | 134.6 | -1954615 | 0.51 | 205 |

Targeting raises return per dollar versus blanket enrolment: under these assumptions, Tier 1 reaches positive net savings ($10,902; 1.03x ROI) when programme costs stay below the $411/patient break-even threshold.

![Forest plot](outputs/forest_plot.png)
![Heat map](outputs/readmission_heatmap.png)
![Calibration](outputs/calibration_curve.png)
![Risk tiers](outputs/risk_tier_rates.png)
![ROC and PR](outputs/roc_pr_curves.png)

## Repository layout
```
data/            raw + processed data (gitignored; created by step 1)
sql/             00 cohort view + 4 epidemiology queries (SQLite; DuckDB-compatible)
src/             01 load | 02 stats+models | 03 run SQL | 04 Excel | 05 Tableau | 06 deck | 07 README | utils | synthetic fallback
r_analysis/      readmission_model.R  (tidyverse, broom, pROC replication)
excel_vba/       Readmission_Executive_Summary.xlsx, RefreshSummary.bas, README_VBA.md
tableau/         denormalised extract, forest-plot data, TABLEAU_DASHBOARD_SPEC.md
presentation/    Hospital_Readmission_Client_Deck.pptx (7 slides)
outputs/         tables (CSV), figures (300 dpi PNG), key_metrics.json
tests/           pytest unit tests
run_all.py       runs the full pipeline
```

## Methodology (clinical / HEOR)
- **Index cohort & independence.** Only the *first* encounter per `patient_nbr` is retained (101,766 encounters -> 71,518 patients) so observations are independent (repeat encounters would violate the independence assumption of chi-square and logistic regression and inflate significance). Discharges to death or hospice (disposition 11, 13, 14, 19, 20, 21) are excluded - those patients cannot be readmitted - along with invalid gender. Final cohort **69,970**.
- **Outcome.** 30-day all-cause readmission (`readmitted == "<30"`). Readmission after >30 days or none is the comparator.
- **Exposures.** Age group, gender, race, admission type, discharge destination, primary diagnosis (ICD-9 groups per Strack et al.), length of stay, lab procedures, procedures, medications, prior outpatient/emergency/inpatient visits (winsorised at 10), number of diagnoses, diabetes-medication use and change, HbA1c testing.
- **Hypothesis tests.** Chi-square (categorical; Cramer's V) and Mann-Whitney U (continuous; rank-biserial r), two-sided, alpha = 0.05; no multiplicity correction (exploratory).
- **Multivariable logistic regression.** Unpenalised maximum likelihood (`statsmodels.Logit`); adjusted odds ratio = exp(beta); 95% Wald CI = exp(beta +/- 1.96 SE). Engine used in this build: **statsmodels**. Reference levels: age 60-69, female, Caucasian, emergency/urgent admission, discharge home, primary diagnosis "Other".
- **Validation.** 5-fold stratified cross-validation of an L2-regularised logistic model (standardised features): ROC-AUC, PR-AUC, Brier score, precision/recall in the top decile; out-of-fold predictions drive the calibration plot and risk tiers.
- **ROI.** Simple expected-value model: avoided readmissions = enrolled readmissions x relative risk reduction; savings = avoided x cost per readmission; less programme cost. Inputs are *assumptions*, not data.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run_all.py            # needs internet for the real UCI data; add --synthetic to force the offline stand-in
pytest -q                    # unit tests
Rscript r_analysis/readmission_model.R    # R replication (after step 1); needs tidyverse, broom, pROC
```
Then: open `excel_vba/Readmission_Executive_Summary.xlsx` (see `excel_vba/README_VBA.md` for the `.xlsm` + macro steps), build the dashboard from `tableau/TABLEAU_DASHBOARD_SPEC.md`, and open `presentation/Hospital_Readmission_Client_Deck.pptx`.

## Verification status (be transparent)
| Component | Status in the build environment |
|---|---|
| Python pipeline, SQL, workbook formulas (recalculated and saved in Microsoft Excel, 0 errors), deck | Executed |
| Unit tests (11) | Executed via pytest -q (11 passed) |
| `statsmodels` path in `fit_logit` | Executed (statsmodels.Logit used in this build) |
| `r_analysis/readmission_model.R` | **Not executed** (R unavailable) - includes a parity check against the Python aOR table |
| `RefreshSummary.bas` macro | **Not executed** (no Excel) - test on a copy |
| Tableau dashboard | Spec and extracts only; the workbook must be built and published in Tableau Public |

## Limitations
Observational 1999-2008 data; same-system readmissions only; ICD-9 era coding; limited clinical and social detail; first encounters only; moderate AUC; ROI assumptions illustrative. See slide 7 of the deck.

## Licence
Code: MIT. Data: UCI dataset, CC BY 4.0 (cite Strack et al., 2014).
