"""Step 3 - Execute sql/*.sql on an in-memory SQLite DB (stdlib; the SQL is DuckDB-compatible too).
Exports one CSV per query + a long-format strata table used by Excel."""
import sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pandas as pd
from utils import ROOT, RAW_CSV, OUT, wilson_ci

SQL_DIR = ROOT / "sql"
QUERIES = {"01_readmission_by_age_gender": "sql_q1_age_gender", "02_readmission_by_diagnosis": "sql_q2_diagnosis",
           "03_readmission_by_los_inpatient": "sql_q3_los_inpatient", "04_readmission_by_medchange_hba1c": "sql_q4_medchange_hba1c"}

def connect(raw: pd.DataFrame) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    raw.to_sql("raw_encounters", con, index=False)
    con.executescript((SQL_DIR / "00_cohort_definition.sql").read_text())
    return con

def main(raw_csv=RAW_CSV, out_dir=OUT):
    out_dir = Path(out_dir); out_dir.mkdir(exist_ok=True, parents=True)
    raw = pd.read_csv(raw_csv, keep_default_na=False, na_values=["", "NA", "NaN"])
    con = connect(raw)
    for f, name in QUERIES.items():
        df = pd.read_sql((SQL_DIR / f"{f}.sql").read_text(), con)
        df["ci95_low_pct"], df["ci95_high_pct"] = [x.round(2) for x in wilson_ci(df.n_readmit_30d, df.n_patients)]
        df.to_csv(out_dir / f"{name}.csv", index=False); print(f"{name}: {len(df)} rows")
    c = pd.read_sql("SELECT * FROM cohort", con)
    long = [pd.DataFrame({"dimension": ["Overall"], "level": ["All patients"], "n": [len(c)], "readmits": [c.readmit_30d.sum()]})]
    for dim, col in [("Age bracket", "age_bracket"), ("Gender", "gender"), ("Primary diagnosis", "diag_group"),
                     ("Length of stay (days)", "los_band"), ("Prior inpatient visits", "inpatient_band"),
                     ("Medication change", "med_change_label"), ("HbA1c testing", "hba1c_tested")]:
        g = c.groupby(col).agg(n=("readmit_30d", "size"), readmits=("readmit_30d", "sum")).reset_index()
        g.insert(0, "dimension", dim); long.append(g.rename(columns={col: "level"}))
    pd.concat(long).to_csv(out_dir / "sql_all_strata.csv", index=False)
    con.close()

if __name__ == "__main__":
    main()
