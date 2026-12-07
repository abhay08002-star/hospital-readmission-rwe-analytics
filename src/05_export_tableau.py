"""Step 5 - Denormalised Tableau Public extract (+ helper tables for the forest plot)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pandas as pd
from utils import COHORT_CSV, OUT, ROOT, read_provenance

COLS = ["encounter_id", "patient_nbr", "readmit_30d", "readmit_label", "age_bracket", "age_grp", "gender", "race_grp", "admit_grp",
        "disch_grp", "diag_group", "time_in_hospital", "los_band", "num_lab_procedures", "num_procedures", "num_medications",
        "number_outpatient", "number_emergency", "number_inpatient", "inpatient_band", "number_diagnoses", "med_change_label",
        "diabetes_med_label", "hba1c_tested", "a1c_result", "risk_score", "risk_tier", "record_count", "data_source"]

def main(out_dir=ROOT / "tableau"):
    out_dir = Path(out_dir); out_dir.mkdir(exist_ok=True, parents=True)
    c = pd.read_csv(COHORT_CSV, keep_default_na=False, na_values=[""])
    s = pd.read_csv(OUT / "cohort_scored.csv")
    d = c.merge(s[["encounter_id", "risk_score", "risk_tier"]], on="encounter_id", how="left")
    d["readmit_label"] = d.readmit_30d.map({1: "Readmitted <30 days", 0: "Not readmitted <30 days"})
    d["med_change_label"] = d.med_change.map({1: "Medication changed", 0: "No medication change"})
    d["diabetes_med_label"] = d.diabetes_med.map({1: "On diabetes medication", 0: "No diabetes medication"})
    d["hba1c_tested"] = d.a1c_tested.map({1: "Tested", 0: "Not tested"})
    d["record_count"] = 1; d["data_source"] = read_provenance()["data_source"]
    d["risk_score"] = d.risk_score.round(4)
    d[COLS].to_csv(out_dir / "hospital_readmission_tableau_extract.csv", index=False)
    o = pd.read_csv(OUT / "logistic_regression_aOR.csv"); o = o[o.term != "const"].copy()
    o["significant"] = o.p_value < .05
    o["direction"] = o.apply(lambda r: "Risk-increasing" if r.significant and r.aOR > 1 else ("Protective" if r.significant else "Not significant"), axis=1)
    o[["label", "aOR", "ci_low", "ci_high", "p_value", "significant", "direction"]].rename(columns={"label": "driver"}).to_csv(out_dir / "forest_plot_data.csv", index=False)
    print("rows:", len(d), "cols:", len(COLS))

if __name__ == "__main__":
    main()
