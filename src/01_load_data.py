"""Step 1 - Load the public UCI 'Diabetes 130-US Hospitals for years 1999-2008' dataset
(https://archive.ics.uci.edu/dataset/296), build the de-duplicated analytic cohort.

Load order: (1) `ucimlrepo` -> (2) direct UCI archive ZIP -> (3) OFFLINE-ONLY synthetic fallback.
Whatever happens is recorded in outputs/data_provenance.json so every downstream artefact states its data source.
"""
import io, json, sys, urllib.request, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pandas as pd
from utils import (RAW_CSV, COHORT_CSV, OUT, PROVENANCE, standardize_raw, build_cohort, cohort_flow)

UCI_ZIP = "https://archive.ics.uci.edu/static/public/296/diabetes+130-us+hospitals+for+years+1999-2008.zip"

def load_uci() -> tuple[pd.DataFrame, str]:
    try:
        from ucimlrepo import fetch_ucirepo
        d = fetch_ucirepo(id=296)
        df = d.data.original if getattr(d.data, "original", None) is not None else pd.concat([d.data.ids, d.data.features, d.data.targets], axis=1)
        return df, "UCI ML Repository via ucimlrepo (id=296)"
    except Exception as e:
        print(f"[load] ucimlrepo unavailable ({type(e).__name__}); trying direct archive URL")
    with urllib.request.urlopen(UCI_ZIP, timeout=60) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    name = next(n for n in z.namelist() if n.endswith("diabetic_data.csv"))
    df = pd.read_csv(z.open(name), keep_default_na=False, na_values=["?"], low_memory=False)
    return df, "UCI ML Repository direct archive ZIP (id=296)"

def main(force_synthetic: bool = False):
    OUT.mkdir(exist_ok=True); RAW_CSV.parent.mkdir(parents=True, exist_ok=True); COHORT_CSV.parent.mkdir(parents=True, exist_ok=True)
    synthetic = force_synthetic
    if not force_synthetic:
        try:
            raw, src = load_uci()
        except Exception as e:
            print(f"[load] UCI download failed ({type(e).__name__}: {e}) -> OFFLINE synthetic fallback")
            synthetic = True
    if synthetic:
        from synthetic_fallback import generate_synthetic
        raw, src = generate_synthetic(), "SYNTHETIC offline fallback (NOT real UCI data)"
    raw = standardize_raw(raw)
    raw.to_csv(RAW_CSV, index=False)
    flow = cohort_flow(raw); flow.to_csv(OUT / "cohort_flow.csv", index=False)
    cohort = build_cohort(raw); cohort.to_csv(COHORT_CSV, index=False)
    PROVENANCE.write_text(json.dumps({"data_source": src, "is_synthetic": synthetic, "n_raw": len(raw),
                                      "n_unique_patients": int(raw.patient_nbr.nunique()), "n_cohort": len(cohort),
                                      "readmit_30d_rate": round(float(cohort.readmit_30d.mean()), 4)}, indent=2))
    print(flow.to_string(index=False)); print("source:", src, "| 30d rate:", round(cohort.readmit_30d.mean() * 100, 2), "%")

if __name__ == "__main__":
    main(force_synthetic="--synthetic" in sys.argv)
