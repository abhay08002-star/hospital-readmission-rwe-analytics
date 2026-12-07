"""Run the whole pipeline in order. Usage: python run_all.py [--synthetic]"""
import subprocess, sys
from pathlib import Path
root = Path(__file__).parent
steps = ["01_load_data", "03_run_sql_queries", "02_statistical_analysis", "04_build_excel", "05_export_tableau",
         "06_build_deck", "07_build_readme"]
for s in steps:
    print(f"\n=== {s} ===", flush=True)
    args = [sys.executable, str(root / "src" / f"{s}.py")] + (["--synthetic"] if s == "01_load_data" and "--synthetic" in sys.argv else [])
    subprocess.run(args, check=True, cwd=root)
print("\nDone. Optional: Rscript r_analysis/readmission_model.R   |   pytest -q")
print("Excel: open excel_vba/Readmission_Executive_Summary.xlsx and follow excel_vba/README_VBA.md (recalculate in Excel on open).")
