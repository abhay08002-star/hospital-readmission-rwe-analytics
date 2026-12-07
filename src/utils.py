"""Shared helpers: paths, cohort construction, ICD-9 grouping, model design, ROI maths.

Cohort rules (mirrored exactly in sql/00_cohort_definition.sql and r_analysis/readmission_model.R):
  1. Keep ONLY the first encounter per patient_nbr (lowest encounter_id) -> independence assumption.
  2. Exclude discharges to death / hospice (discharge_disposition_id 11,13,14,19,20,21): cannot be readmitted.
  3. Exclude gender 'Unknown/Invalid'.
Outcome: readmit_30d = 1 if readmitted == '<30'.
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_RAW, DATA_PROC, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed", ROOT / "outputs"
EXCLUDED_DISCHARGE = [11, 13, 14, 19, 20, 21]
RAW_CSV = DATA_RAW / "diabetic_data.csv"
COHORT_CSV = DATA_PROC / "cohort.csv"
PROVENANCE = OUT / "data_provenance.json"

# ---------------------------------------------------------------- ICD-9 grouping (Strack et al., 2014)
def icd9_group(code) -> str:
    if code is None or (isinstance(code, float) and np.isnan(code)):
        return "Other"
    c = str(code).strip()
    if c.startswith("250"):
        return "Diabetes"
    if c[:1] in ("V", "E"):
        return "Other"
    try:
        n = int(float(c))
    except ValueError:
        return "Other"
    if 390 <= n <= 459 or n == 785: return "Circulatory"
    if 460 <= n <= 519 or n == 786: return "Respiratory"
    if 520 <= n <= 579 or n == 787: return "Digestive"
    if 580 <= n <= 629 or n == 788: return "Genitourinary"
    if 140 <= n <= 239: return "Neoplasms"
    if 710 <= n <= 739: return "Musculoskeletal"
    if 800 <= n <= 999: return "Injury"
    return "Other"

AGE_GRP = {"[0-10)": "<40", "[10-20)": "<40", "[20-30)": "<40", "[30-40)": "<40", "[40-50)": "40-59",
           "[50-60)": "40-59", "[60-70)": "60-69", "[70-80)": "70-79", "[80-90)": "80+", "[90-100)": "80+"}

def _admit_grp(i):
    return "Emergency/Urgent" if i in (1, 2, 7) else ("Elective" if i == 3 else "Other/Unknown")

def _disch_grp(i):
    if i == 1: return "Home"
    if i in (6, 8): return "Home health"
    if i in (3, 4, 5, 15, 22, 23, 24, 30): return "Post-acute facility"
    return "Other"

def _band(s, edges, labels):
    return pd.cut(s, bins=edges, labels=labels, right=True).astype(str)

def standardize_raw(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise 'None' strings that pandas/ucimlrepo may have parsed as NaN."""
    df = df.copy()
    for c in ("A1Cresult", "max_glu_serum"):
        if c in df: df[c] = df[c].fillna("None")
    return df

def derive_features(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["readmit_30d"] = (d["readmitted"] == "<30").astype(int)
    d["age_bracket"] = d["age"]
    d["age_grp"] = d["age"].map(AGE_GRP)
    race = d["race"].fillna("Unknown")
    d["race_grp"] = np.where(race.isin(["Caucasian", "AfricanAmerican", "Unknown"]), race, "Other")
    d["admit_grp"] = d["admission_type_id"].map(_admit_grp)
    d["disch_grp"] = d["discharge_disposition_id"].map(_disch_grp)
    codes = d["diag_1"].astype(object)
    lut = {c: icd9_group(c) for c in codes.unique()}
    d["diag_group"] = codes.map(lut)
    d["los_band"] = _band(d["time_in_hospital"], [0, 2, 4, 7, 999], ["1-2", "3-4", "5-7", "8+"])
    d["inpatient_band"] = _band(d["number_inpatient"], [-1, 0, 1, 2, 999], ["0", "1", "2", "3+"])
    d["med_change"] = (d["change"] == "Ch").astype(int)
    d["diabetes_med"] = (d["diabetesMed"] == "Yes").astype(int)
    d["a1c_result"] = d["A1Cresult"]
    d["a1c_tested"] = (d["A1Cresult"] != "None").astype(int)
    return d

def cohort_flow(raw: pd.DataFrame) -> pd.DataFrame:
    steps = [("Raw encounters", len(raw))]
    df = raw.sort_values("encounter_id").drop_duplicates("patient_nbr", keep="first")
    steps.append(("Unique patients (first encounter only)", len(df)))
    df = df[~df["discharge_disposition_id"].isin(EXCLUDED_DISCHARGE)]
    steps.append(("After excluding death/hospice discharges", len(df)))
    df = df[df["gender"].isin(["Male", "Female"])]
    steps.append(("Final analytic cohort (valid gender)", len(df)))
    return pd.DataFrame(steps, columns=["step", "n"])

def build_cohort(raw: pd.DataFrame) -> pd.DataFrame:
    df = standardize_raw(raw).sort_values("encounter_id").drop_duplicates("patient_nbr", keep="first")
    df = df[~df["discharge_disposition_id"].isin(EXCLUDED_DISCHARGE)]
    df = df[df["gender"].isin(["Male", "Female"])]
    return derive_features(df.reset_index(drop=True))

# ---------------------------------------------------------------- model design
CAT_SPEC = {  # column: (reference level, ordered levels)
    "age_grp": ("60-69", ["<40", "40-59", "60-69", "70-79", "80+"]),
    "gender": ("Female", ["Female", "Male"]),
    "race_grp": ("Caucasian", ["Caucasian", "AfricanAmerican", "Other", "Unknown"]),
    "admit_grp": ("Emergency/Urgent", ["Emergency/Urgent", "Elective", "Other/Unknown"]),
    "disch_grp": ("Home", ["Home", "Home health", "Post-acute facility", "Other"]),
    "diag_group": ("Other", ["Other", "Circulatory", "Diabetes", "Respiratory", "Digestive", "Injury",
                              "Musculoskeletal", "Genitourinary", "Neoplasms"]),
}
NUM_SPEC = {  # column: (divisor, clip_upper, label)
    "time_in_hospital": (1, None, "Length of stay (per day)"),
    "num_lab_procedures": (10, None, "Lab procedures (per 10)"),
    "num_procedures": (1, None, "Procedures (per 1)"),
    "num_medications": (5, None, "Medications (per 5)"),
    "number_outpatient": (1, 10, "Prior outpatient visits (per visit)"),
    "number_emergency": (1, 10, "Prior emergency visits (per visit)"),
    "number_inpatient": (1, 10, "Prior inpatient visits (per visit)"),
    "number_diagnoses": (1, None, "Number of diagnoses (per 1)"),
}
BIN_SPEC = {"med_change": "Diabetes medication changed", "diabetes_med": "On diabetes medication",
            "a1c_tested": "HbA1c tested"}

def design_matrix(df: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame(index=df.index)
    for col, (ref, levels) in CAT_SPEC.items():
        for lv in levels:
            if lv != ref:
                X[f"{col}[{lv}]"] = (df[col] == lv).astype(float)
    for col, (div, clip, _) in NUM_SPEC.items():
        s = df[col].astype(float)
        X[col] = (s.clip(upper=clip) if clip else s) / div
    for col in BIN_SPEC:
        X[col] = df[col].astype(float)
    return X

def pretty(term: str) -> str:
    if term in NUM_SPEC: return NUM_SPEC[term][2]
    if term in BIN_SPEC: return BIN_SPEC[term]
    if "[" in term:
        col, lv = term.rstrip("]").split("[", 1)
        ref = CAT_SPEC[col][0]
        names = {"age_grp": "Age", "gender": "Gender", "race_grp": "Race", "admit_grp": "Admission type",
                 "disch_grp": "Discharge to", "diag_group": "Primary dx"}
        return f"{names[col]}: {lv} (vs {ref})"
    return term

# ---------------------------------------------------------------- logistic regression + odds ratios
def irls_logit(X, y, max_iter=50, tol=1e-9):
    """Unpenalised logistic regression by IRLS (numerically equivalent to statsmodels Logit)."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    b = np.zeros(X.shape[1])
    for _ in range(max_iter):
        eta = X @ b
        mu = 1 / (1 + np.exp(-eta))
        w = np.clip(mu * (1 - mu), 1e-10, None)
        z = eta + (y - mu) / w
        XtW = X.T * w
        b_new = np.linalg.solve(XtW @ X, XtW @ z)
        done = np.max(np.abs(b_new - b)) < tol
        b = b_new
        if done: break
    mu = 1 / (1 + np.exp(-(X @ b)))
    w = np.clip(mu * (1 - mu), 1e-10, None)
    cov = np.linalg.inv((X.T * w) @ X)
    return b, np.sqrt(np.diag(cov))

def odds_ratio_table(beta, se, terms) -> pd.DataFrame:
    """aOR = exp(beta); 95% Wald CI = exp(beta +/- 1.96*se); two-sided z-test p-value."""
    from scipy.stats import norm
    beta, se = np.asarray(beta, float), np.asarray(se, float)
    z = beta / se
    t = pd.DataFrame({"term": terms, "coef": beta, "se": se, "aOR": np.exp(beta),
                      "ci_low": np.exp(beta - 1.96 * se), "ci_high": np.exp(beta + 1.96 * se),
                      "p_value": 2 * norm.sf(np.abs(z))})
    return t

def fit_logit(X: pd.DataFrame, y) -> tuple[pd.DataFrame, str]:
    Xc = X.copy(); Xc.insert(0, "const", 1.0)
    try:
        import statsmodels.api as sm
        res = sm.Logit(np.asarray(y, float), Xc).fit(disp=0, maxiter=100)
        beta, se, engine = res.params.values, res.bse.values, "statsmodels"
    except ImportError:
        beta, se = irls_logit(Xc.values, y)
        engine = "numpy-IRLS (statsmodels not installed)"
    t = odds_ratio_table(beta, se, list(Xc.columns))
    t["label"] = t["term"].map(lambda s: "Intercept" if s == "const" else pretty(s))
    return t, engine

# ---------------------------------------------------------------- misc
def wilson_ci(k, n, z=1.96):
    k, n = np.asarray(k, float), np.asarray(n, float)
    p = k / n
    den = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / den
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / den
    return 100 * (centre - half), 100 * (centre + half)

# Illustrative ROI assumptions -- EDIT; not findings. See README "Assumptions".
ROI_DEFAULTS = dict(readmit_cost=15200.0, program_cost=400.0, rel_risk_reduction=0.15, per_discharges=10000)

def roi_table(tiers: pd.DataFrame, **kw) -> pd.DataFrame:
    a = {**ROI_DEFAULTS, **kw}
    rows, cum_n, cum_r = [], 0.0, 0.0
    for _, r in tiers.sort_values("tier").iterrows():
        cum_n += r["pct_cohort"] / 100 * a["per_discharges"]
        cum_r += r["pct_cohort"] / 100 * a["per_discharges"] * r["rate_pct"] / 100
        avoided = cum_r * a["rel_risk_reduction"]
        gross, cost = avoided * a["readmit_cost"], cum_n * a["program_cost"]
        rows.append({"strategy": f"Enrol through {r['tier']}", "enrolled_per_10k": round(cum_n),
                     "readmissions_in_enrolled": round(cum_r, 1), "readmissions_avoided": round(avoided, 1),
                     "gross_savings_usd": round(gross), "program_cost_usd": round(cost),
                     "net_savings_usd": round(gross - cost), "roi_ratio": round(gross / cost, 2) if cost else np.nan,
                     "cost_per_readmission_avoided": round(cost / avoided) if avoided else np.nan,
                     "break_even_cost_per_enrolled": round(gross / cum_n) if cum_n else np.nan})
    return pd.DataFrame(rows)

def read_provenance() -> dict:
    return json.loads(PROVENANCE.read_text()) if PROVENANCE.exists() else {"data_source": "unknown", "is_synthetic": True}


def roi_sensitivity(tiers: pd.DataFrame, costs=(100, 200, 300, 400), rrrs=(0.10, 0.15, 0.20, 0.25), through="Tier 1") -> pd.DataFrame:
    """Net savings per 10k discharges when enrolling tiers up to `through`, across programme cost x risk reduction."""
    rows = []
    for c in costs:
        for r in rrrs:
            t = roi_table(tiers, program_cost=c, rel_risk_reduction=r)
            rows.append({"program_cost_per_patient": c, "rel_risk_reduction": r,
                         **{f"net_usd_{x.split()[-1]}": int(v) for x, v in zip(t.strategy, t.net_savings_usd)}})
    return pd.DataFrame(rows)
