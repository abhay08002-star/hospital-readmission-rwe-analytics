# data/
Populated by `python src/01_load_data.py` (gitignored):
- `raw/diabetic_data.csv` - UCI "Diabetes 130-US hospitals for years 1999-2008" (public, de-identified; CC BY 4.0).
- `processed/cohort.csv` - de-duplicated analytic cohort (first encounter per patient, death/hospice discharges excluded).

If the machine is offline, the loader falls back to a **synthetic stand-in** and records this in `outputs/data_provenance.json`.
