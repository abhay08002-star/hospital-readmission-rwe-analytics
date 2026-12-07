"""Step 7 - (Re)generate README.md so every number comes from the latest outputs/."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pandas as pd
from utils import OUT, ROOT, ROI_DEFAULTS

def md(df, floatfmt=None):
    cols = list(df.columns); out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for r in df.itertuples(index=False): out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)

def main():
    m = json.loads((OUT / "key_metrics.json").read_text()); syn = m["is_synthetic"]
    flow = pd.read_csv(OUT / "cohort_flow.csv"); tiers = pd.read_csv(OUT / "risk_tiers.csv"); roi = pd.read_csv(OUT / "roi_scenarios.csv")
    orr = pd.read_csv(OUT / "logistic_regression_aOR.csv"); orr = orr[orr.term != "const"]
    sig = orr[orr.p_value < .05]
    fmt = lambda d: pd.DataFrame({"Driver": d.label, "aOR": d.aOR.round(2), "95% CI": d.ci_low.round(2).astype(str) + "-" + d.ci_high.round(2).astype(str),
                                  "p": d.p_value.map(lambda p: "<0.001" if p < .001 else f"{p:.3f}")})
    t = tiers.copy(); t = pd.DataFrame({"Tier": t.risk_tier, "% cohort": t.pct_cohort.round(1), "Readmit rate %": t.rate_pct.round(1), "Lift": t.lift.round(2), "% of readmits": t.pct_readmits_captured.round(1)})
    r = pd.DataFrame({"Strategy": roi.strategy, "Enrolled/10k": roi.enrolled_per_10k, "Avoided": roi.readmissions_avoided, "Net savings $": roi.net_savings_usd, "ROI x": roi.roi_ratio, "Break-even $/pt": roi.break_even_cost_per_enrolled})
    banner = (f"""> ## WARNING - results below were generated from a SYNTHETIC stand-in dataset
> This copy of the repo was built in an offline environment, so `src/01_load_data.py` could not reach the UCI archive and used its
> offline fallback generator (`src/synthetic_fallback.py`). The effect sizes below were *simulated*, so **they are not findings about real
> patients** and the numbers will differ on the real data. Run `python run_all.py` with internet access to regenerate every table,
> chart, workbook and slide from the real public UCI dataset (this README regenerates automatically).
""" if syn else "> Results below were generated from the real public UCI dataset.")
    txt = f"""# Hospital Readmission RWE & HEOR Analytics

**Business question:** *Which patient and hospital factors drive 30-day hospital readmission among diabetic patients, and where should hospital leadership focus targeted post-discharge interventions?*

An end-to-end Real-World Evidence (RWE) / Health Economics & Outcomes Research (HEOR) portfolio project: SQL epidemiology -> Python & R statistical modelling -> Excel/VBA tooling -> Tableau dashboard -> client-style consulting deck. Built to mirror the day-to-day toolkit of a Decision Analytics (RWD/RWE/HEOR) associate role: SQL, Python, R, Excel + VBA, Tableau, and executive storytelling.

{banner}

## Data and attribution
This project uses the **public UCI "Diabetes 130-US hospitals for years 1999-2008" dataset** (Strack et al., 2014; UCI Machine Learning Repository, id 296, https://archive.ics.uci.edu/dataset/296; licence CC BY 4.0): 101,766 de-identified inpatient encounters from 130 US hospitals.
*Strack B, DeShazo JP, Gennings C, et al. Impact of HbA1c measurement on hospital readmission rates: analysis of 70,000 clinical database patient records. BioMed Research International, 2014.*

`src/01_load_data.py` loads the real data via `ucimlrepo`, falls back to the direct UCI ZIP URL, and **only if both fail (offline)** generates a clearly-labelled synthetic stand-in. The source used for this build is recorded in `outputs/data_provenance.json`: **`{m['data_source']}`**.

## Key findings (this build; n = {m['n_cohort']:,} unique patients)
- **Baseline:** {m['n_readmit']:,} patients ({m['overall_rate_pct']:.1f}%) were readmitted within 30 days of the index discharge.
- **Top independent risk-increasing factors:**

{md(fmt(sig[sig.aOR > 1].head(6)))}

- **Discrimination (5-fold stratified CV):** ROC-AUC **{m['cv_auc_mean']:.3f}** (SD {m['cv_auc_sd']:.3f}); PR-AUC {m['cv_pr_auc_mean']:.3f} against {m['overall_rate_pct']/100:.3f} prevalence. This is a moderately informative triage score, not an individual prognosis tool.
- **Where to focus (out-of-fold risk tiers):**

{md(t)}

- **Illustrative ROI per 10,000 discharges** (assumptions: ${ROI_DEFAULTS['readmit_cost']:,.0f}/readmission, ${ROI_DEFAULTS['program_cost']:,.0f}/enrolled patient, {ROI_DEFAULTS['rel_risk_reduction']:.0%} relative risk reduction - **all editable, none empirical**):

{md(r)}

Targeting raises return per dollar versus blanket enrolment, but under these assumptions no tier reaches break-even unless the programme costs less than the break-even column - a design constraint for a light-touch bundle.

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
- **Index cohort & independence.** Only the *first* encounter per `patient_nbr` is retained ({flow.n.iloc[0]:,} encounters -> {flow.n.iloc[1]:,} patients) so observations are independent (repeat encounters would violate the independence assumption of chi-square and logistic regression and inflate significance). Discharges to death or hospice (disposition 11, 13, 14, 19, 20, 21) are excluded - those patients cannot be readmitted - along with invalid gender. Final cohort **{m['n_cohort']:,}**.
- **Outcome.** 30-day all-cause readmission (`readmitted == "<30"`). Readmission after >30 days or none is the comparator.
- **Exposures.** Age group, gender, race, admission type, discharge destination, primary diagnosis (ICD-9 groups per Strack et al.), length of stay, lab procedures, procedures, medications, prior outpatient/emergency/inpatient visits (winsorised at 10), number of diagnoses, diabetes-medication use and change, HbA1c testing.
- **Hypothesis tests.** Chi-square (categorical; Cramer's V) and Mann-Whitney U (continuous; rank-biserial r), two-sided, alpha = 0.05; no multiplicity correction (exploratory).
- **Multivariable logistic regression.** Unpenalised maximum likelihood (`statsmodels.Logit`); adjusted odds ratio = exp(beta); 95% Wald CI = exp(beta +/- 1.96 SE). Engine used in this build: **{m['engine']}**. Reference levels: age 60-69, female, Caucasian, emergency/urgent admission, discharge home, primary diagnosis "Other".
- **Validation.** 5-fold stratified cross-validation of an L2-regularised logistic model (standardised features): ROC-AUC, PR-AUC, Brier score, precision/recall in the top decile; out-of-fold predictions drive the calibration plot and risk tiers.
- **ROI.** Simple expected-value model: avoided readmissions = enrolled readmissions x relative risk reduction; savings = avoided x cost per readmission; less programme cost. Inputs are *assumptions*, not data.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate       # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
python run_all.py            # needs internet for the real UCI data; add --synthetic to force the offline stand-in
pytest -q                    # unit tests
Rscript r_analysis/readmission_model.R    # R replication (after step 1); needs tidyverse, broom, pROC
```
Then: open `excel_vba/Readmission_Executive_Summary.xlsx` (see `excel_vba/README_VBA.md` for the `.xlsm` + macro steps), build the dashboard from `tableau/TABLEAU_DASHBOARD_SPEC.md`, and open `presentation/Hospital_Readmission_Client_Deck.pptx`.

## Verification status (be transparent)
| Component | Status in the build environment |
|---|---|
| Python pipeline, SQL, workbook formulas (LibreOffice recalc, 0 errors), deck | Executed |
| Unit tests (11) | Executed with a plain-Python runner; written for `pytest` (not installable offline) |
| `statsmodels` path in `fit_logit` | **Not executed** (library unavailable offline); the numpy IRLS fallback that *was* run is the same maximum-likelihood estimator |
| `r_analysis/readmission_model.R` | **Not executed** (R unavailable) - includes a parity check against the Python aOR table |
| `RefreshSummary.bas` macro | **Not executed** (no Excel) - test on a copy |
| Tableau dashboard | Spec and extracts only; the workbook must be built and published in Tableau Public |

## Limitations
Observational 1999-2008 data; same-system readmissions only; ICD-9 era coding; limited clinical and social detail; first encounters only; moderate AUC; ROI assumptions illustrative. See slide 7 of the deck.

## Licence
Code: MIT. Data: UCI dataset, CC BY 4.0 (cite Strack et al., 2014).
"""
    (ROOT / "README.md").write_text(txt)
    print("README.md written")

if __name__ == "__main__":
    main()
