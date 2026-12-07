"""Unit tests (pytest). Cover: cohort de-duplication, odds-ratio maths, SQL/Python cohort parity, output generation."""
import importlib, math, sqlite3, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import utils
from synthetic_fallback import generate_synthetic

def _raw(n_enc=4000, n_pat=2800, seed=1):
    return utils.standardize_raw(generate_synthetic(n_enc, n_pat, seed))

# ---------------- cohort de-duplication ----------------
def test_one_row_per_patient_and_first_encounter_kept():
    raw = _raw(); c = utils.build_cohort(raw)
    assert c.patient_nbr.is_unique
    first = raw.sort_values("encounter_id").drop_duplicates("patient_nbr").set_index("patient_nbr").encounter_id
    assert (c.set_index("patient_nbr").encounter_id == first.reindex(c.patient_nbr).values).all()

def test_exclusions_applied():
    raw = _raw(); c = utils.build_cohort(raw)
    assert not c.discharge_disposition_id.isin(utils.EXCLUDED_DISCHARGE).any()
    assert set(c.gender) <= {"Male", "Female"}

def test_dedup_on_handmade_frame():
    raw = pd.DataFrame({"encounter_id": [3, 1, 2, 4], "patient_nbr": [10, 10, 11, 12], "gender": ["Male"] * 4,
                        "discharge_disposition_id": [1, 11, 1, 1], "readmitted": ["<30", "NO", ">30", "NO"], "age": ["[60-70)"] * 4,
                        "race": ["Caucasian"] * 4, "diag_1": ["250.1", "428", "486", "V57"], "admission_type_id": [1] * 4,
                        "time_in_hospital": [2, 3, 4, 5], "number_inpatient": [0, 1, 2, 3], "A1Cresult": ["None"] * 4,
                        "change": ["Ch", "No", "No", "No"], "diabetesMed": ["Yes"] * 4})
    c = utils.build_cohort(raw)
    # patient 10's FIRST encounter (id 1) ended in death -> patient excluded entirely (not replaced by encounter 3)
    assert sorted(c.patient_nbr) == [11, 12]

def test_cohort_flow_is_monotone():
    f = utils.cohort_flow(_raw())
    assert f.n.is_monotonic_decreasing and f.n.iloc[0] > f.n.iloc[1]

# ---------------- ICD-9 grouping ----------------
def test_icd9_groups():
    g = utils.icd9_group
    assert g("250.83") == "Diabetes" and g("428") == "Circulatory" and g("785") == "Circulatory"
    assert g("486") == "Respiratory" and g("V57") == "Other" and g(None) == "Other" and g("E909") == "Other"
    assert g("560") == "Digestive" and g("820") == "Injury"

# ---------------- odds ratios ----------------
def test_odds_ratio_formula():
    t = utils.odds_ratio_table([np.log(2.0)], [0.1], ["x"]).iloc[0]
    assert math.isclose(t.aOR, 2.0) and math.isclose(t.ci_low, math.exp(math.log(2) - 0.196)) and math.isclose(t.ci_high, math.exp(math.log(2) + 0.196))
    assert t.p_value < 1e-10

def test_logit_recovers_known_coefficients():
    rng = np.random.default_rng(0); n = 40000
    x1, x2 = rng.normal(size=n), rng.binomial(1, .4, n)
    y = rng.random(n) < 1 / (1 + np.exp(-(-1.0 + 0.5 * x1 + 0.8 * x2)))
    b, se = utils.irls_logit(np.column_stack([np.ones(n), x1, x2]), y)
    assert np.allclose(b, [-1.0, 0.5, 0.8], atol=0.06) and (se > 0).all()
    t, _ = utils.fit_logit(pd.DataFrame({"x1": x1, "x2": x2}), y)
    row = t[t.term == "x2"].iloc[0]
    assert row.ci_low < math.exp(0.8) < row.ci_high and row.p_value < 0.001

def test_wilson_ci_brackets_rate():
    lo, hi = utils.wilson_ci(100, 1000); assert lo < 10 < hi

def test_roi_table_logic():
    tiers = pd.DataFrame({"tier": ["Tier 1", "Tier 2"], "pct_cohort": [10.0, 90.0], "rate_pct": [20.0, 5.0]})
    r = utils.roi_table(tiers, readmit_cost=1000, program_cost=100, rel_risk_reduction=0.5, per_discharges=1000).iloc[0]
    assert r.enrolled_per_10k == 100 and math.isclose(r.readmissions_avoided, 10.0) and r.net_savings_usd == 0  # gross 10,000 - programme 10,000

# ---------------- SQL cohort == Python cohort ----------------
def test_sql_cohort_matches_python():
    raw = _raw(); c = utils.build_cohort(raw)
    sqlmod = importlib.import_module("03_run_sql_queries")
    con = sqlmod.connect(raw)
    s = pd.read_sql("SELECT COUNT(*) n, SUM(readmit_30d) r FROM cohort", con).iloc[0]
    assert s.n == len(c) and s.r == c.readmit_30d.sum()
    py = c.groupby("diag_group").size().sort_index()
    sq = pd.read_sql("SELECT diag_group, COUNT(*) n FROM cohort GROUP BY diag_group", con).set_index("diag_group").n.sort_index()
    assert (py.values == sq.values).all() and list(py.index) == list(sq.index)

# ---------------- output generation ----------------
def test_analysis_generates_outputs():
    c = utils.build_cohort(_raw(12000, 8500, 3)); ana = importlib.import_module("02_statistical_analysis")
    with tempfile.TemporaryDirectory() as d:
        km = ana.run_analysis(c, d, dpi=60)
        for f in ["table1_descriptives.csv", "hypothesis_tests.csv", "logistic_regression_aOR.csv", "cv_metrics.csv", "risk_tiers.csv",
                  "roi_scenarios.csv", "forest_plot.png", "calibration_curve.png", "roc_pr_curves.png", "key_metrics.json"]:
            assert (Path(d) / f).stat().st_size > 0, f
        t = pd.read_csv(Path(d) / "logistic_regression_aOR.csv")
        assert {"aOR", "ci_low", "ci_high", "p_value"} <= set(t.columns) and (t.ci_low <= t.aOR).all() and (t.aOR <= t.ci_high).all()
        cv = pd.read_csv(Path(d) / "cv_metrics.csv"); assert len(cv[cv.fold.isin(list("12345"))]) == 5
        assert 0.5 < km["cv_auc_mean"] < 1 and abs(km["overall_rate_pct"] - 100 * c.readmit_30d.mean()) < 0.01
        tiers = pd.read_csv(Path(d) / "risk_tiers.csv"); assert tiers.n.sum() == len(c) and tiers.rate_pct.iloc[0] > tiers.rate_pct.iloc[-1]
