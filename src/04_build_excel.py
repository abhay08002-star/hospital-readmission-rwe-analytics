"""Step 4 - Build excel_vba/Readmission_Executive_Summary.xlsx (formula-driven; run LibreOffice recalc afterwards)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import ColorScaleRule, FormulaRule, DataBarRule
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from utils import OUT, ROOT, ROI_DEFAULTS, read_provenance

NAVY, ORANGE, LIGHT = "0B2545", "E8751A", "F2F4F8"
F = lambda **k: Font(name="Arial", **k)
HDR = dict(font=F(bold=True, color="FFFFFF", size=10), fill=PatternFill("solid", fgColor=NAVY), alignment=Alignment(horizontal="center", vertical="center", wrap_text=True))
thin = Side(style="thin", color="D0D5DD")

def header(ws, row, labels, col=1):
    for i, l in enumerate(labels):
        c = ws.cell(row, col + i, l)
        for k, v in HDR.items(): setattr(c, k, v)

def style_body(ws, r1, r2, c1, c2):
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            cell = ws.cell(r, c); cell.border = Border(bottom=thin)
            if cell.font == Font() or cell.font.name != "Arial": cell.font = F(size=10)

def widths(ws, w):
    for i, x in enumerate(w, 1): ws.column_dimensions[get_column_letter(i)].width = x

def main(out_path=ROOT / "excel_vba" / "Readmission_Executive_Summary.xlsx"):
    prov = read_provenance()
    strata = pd.read_csv(OUT / "sql_all_strata.csv")
    q1, q3 = pd.read_csv(OUT / "sql_q1_age_gender.csv"), pd.read_csv(OUT / "sql_q3_los_inpatient.csv")
    orr = pd.read_csv(OUT / "logistic_regression_aOR.csv"); orr = orr[orr.term != "const"]
    orr["sig_up"] = (orr.p_value < .05) & (orr.aOR > 1)
    orr = orr.sort_values(["sig_up", "aOR"], ascending=[False, False])
    tiers = pd.read_csv(OUT / "risk_tiers.csv")
    wb = Workbook()
    # ---------------- Cohort_Metrics ----------------
    wm = wb.active; wm.title = "Cohort_Metrics"
    header(wm, 1, ["Dimension", "Level", "Encounters", "Readmits_30d", "Readmit_Rate", "Index_vs_Overall", "Priority_Flag"])
    for i, r in enumerate(strata.itertuples(index=False), 2):
        wm.cell(i, 1, r.dimension); wm.cell(i, 2, str(r.level)); wm.cell(i, 3, int(r.n)); wm.cell(i, 4, int(r.readmits))
        wm.cell(i, 5, f"=IF(C{i}=0,0,D{i}/C{i})").number_format = "0.0%"
        wm.cell(i, 6, f"=IF($E$2=0,0,E{i}/$E$2)").number_format = "0.00"
        wm.cell(i, 7, f'=IF(ROW()=2,"",IF(F{i}>=1.25,"HIGH",IF(F{i}>=1.1,"WATCH","")))')
        wm.cell(i, 3).number_format = wm.cell(i, 4).number_format = "#,##0"
    last = len(strata) + 1
    style_body(wm, 2, last, 1, 7); widths(wm, [26, 24, 13, 14, 14, 16, 14]); wm.freeze_panes = "A2"
    wm["I1"] = "Thresholds: HIGH >= 1.25x overall rate; WATCH >= 1.10x (editable in VBA constants). Counts from sql_all_strata.csv."
    wm["I1"].font = F(italic=True, size=8, color="666666")
    wm.conditional_formatting.add(f"E3:E{last}", ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max", end_color=ORANGE))
    wm.conditional_formatting.add(f"G2:G{last}", FormulaRule(formula=['G2="HIGH"'], fill=PatternFill("solid", bgColor="F8CBAD"), font=Font(bold=True, color="9C0006")))
    wm.conditional_formatting.add(f"G2:G{last}", FormulaRule(formula=['G2="WATCH"'], fill=PatternFill("solid", bgColor="FFEB9C"), font=Font(color="9C5700")))
    # ---------------- raw data sheets ----------------
    d1 = wb.create_sheet("Data_Q1"); header(d1, 1, ["age_bracket", "gender", "n_patients", "n_readmit_30d"])
    for i, r in enumerate(q1.itertuples(index=False), 2):
        for j, v in enumerate([r.age_bracket, r.gender, int(r.n_patients), int(r.n_readmit_30d)], 1): d1.cell(i, j, v)
    style_body(d1, 2, len(q1) + 1, 1, 4); widths(d1, [14, 10, 12, 14])
    d3 = wb.create_sheet("Data_Q3"); header(d3, 1, ["los_band", "inpatient_band", "n_patients", "n_readmit_30d"])
    for i, r in enumerate(q3.itertuples(index=False), 2):
        for j, v in enumerate([str(r.los_band), str(r.inpatient_band), int(r.n_patients), int(r.n_readmit_30d)], 1): d3.cell(i, j, v)
    style_body(d3, 2, len(q3) + 1, 1, 4); widths(d3, [12, 14, 12, 14])
    # ---------------- Pivot_Tables ----------------
    pv = wb.create_sheet("Pivot_Tables")
    pv["A1"] = "Pivot-style tables (live SUMIFS on Data_Q1 / Data_Q3)"; pv["A1"].font = F(bold=True, size=13, color=NAVY)
    pv["A3"] = "30-day readmission rate: prior inpatient visits (rows) x length of stay in days (columns)"; pv["A3"].font = F(bold=True, size=10)
    los, inp = ["1-2", "3-4", "5-7", "8+"], ["0", "1", "2", "3+"]
    header(pv, 4, ["Prior inpatient \\ LOS"] + los)
    for i, b in enumerate(inp, 5):
        pv.cell(i, 1, b).font = F(bold=True)
        for j, l in enumerate(los, 2):
            col = get_column_letter(j)
            pv.cell(i, j, f'=IFERROR(SUMIFS(Data_Q3!$D:$D,Data_Q3!$A:$A,{col}$4,Data_Q3!$B:$B,$A{i})/SUMIFS(Data_Q3!$C:$C,Data_Q3!$A:$A,{col}$4,Data_Q3!$B:$B,$A{i}),0)').number_format = "0.0%"
    pv.conditional_formatting.add("B5:E8", ColorScaleRule(start_type="min", start_color="FFF5EB", mid_type="percentile", mid_value=50, mid_color="FDBE85", end_type="max", end_color="D94701"))
    pv["A11"] = "30-day readmission rate: age bracket x gender"; pv["A11"].font = F(bold=True, size=10)
    header(pv, 12, ["Age bracket", "Female", "Male"])
    for i, a in enumerate(sorted(q1.age_bracket.unique()), 13):
        pv.cell(i, 1, a).font = F(bold=True)
        for j, g in enumerate(["Female", "Male"], 2):
            pv.cell(i, j, f'=IFERROR(SUMIFS(Data_Q1!$D:$D,Data_Q1!$A:$A,$A{i},Data_Q1!$B:$B,{get_column_letter(j)}$12)/SUMIFS(Data_Q1!$C:$C,Data_Q1!$A:$A,$A{i},Data_Q1!$B:$B,{get_column_letter(j)}$12),0)').number_format = "0.0%"
    pv.conditional_formatting.add("B13:C22", ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max", end_color=ORANGE))
    style_body(pv, 5, 8, 1, 5); style_body(pv, 13, 22, 1, 3); widths(pv, [24, 12, 12, 12, 12])
    # ---------------- Odds_Ratios ----------------
    wo = wb.create_sheet("Odds_Ratios"); header(wo, 1, ["Driver", "Adjusted OR", "95% CI low", "95% CI high", "p-value", "Direction"])
    for i, r in enumerate(orr.itertuples(index=False), 2):
        for j, v in enumerate([r.label, r.aOR, r.ci_low, r.ci_high, r.p_value], 1): wo.cell(i, j, float(v) if j > 1 else v)
        for j in (2, 3, 4): wo.cell(i, j).number_format = "0.000"
        wo.cell(i, 5).number_format = "0.0000"
        wo.cell(i, 6, f'=IF(E{i}<0.05,IF(B{i}>1,"Risk up","Protective"),"n.s.")')
    lo = len(orr) + 1; style_body(wo, 2, lo, 1, 6); widths(wo, [46, 12, 12, 12, 10, 12]); wo.freeze_panes = "A2"
    wo.conditional_formatting.add(f"A2:F{lo}", FormulaRule(formula=['AND($E2<0.05,$B2>1)'], fill=PatternFill("solid", bgColor="F8CBAD")))
    wo.conditional_formatting.add(f"A2:F{lo}", FormulaRule(formula=['AND($E2<0.05,$B2<1)'], fill=PatternFill("solid", bgColor="C6EFCE")))
    wo[f"A{lo+2}"] = "Source: multivariate logistic regression (src/02_statistical_analysis.py). Red = significant risk-increasing; green = significant protective (p<0.05)."
    wo[f"A{lo+2}"].font = F(italic=True, size=8, color="666666")
    # ---------------- Risk_Tiers ----------------
    rt = wb.create_sheet("Risk_Tiers")
    header(rt, 1, ["Risk tier", "Patients", "Readmits_30d", "Readmit_Rate", "% of cohort", "Lift vs avg", "% of readmits captured"])
    for i, r in enumerate(tiers.itertuples(index=False), 2):
        rt.cell(i, 1, r.risk_tier); rt.cell(i, 2, int(r.n)); rt.cell(i, 3, int(r.readmits))
        rt.cell(i, 4, f"=C{i}/B{i}").number_format = "0.0%"; rt.cell(i, 5, f"=B{i}/SUM($B$2:$B$5)").number_format = "0.0%"
        rt.cell(i, 6, f"=D{i}/(SUM($C$2:$C$5)/SUM($B$2:$B$5))").number_format = "0.00x"; rt.cell(i, 7, f"=C{i}/SUM($C$2:$C$5)").number_format = "0.0%"
    style_body(rt, 2, 5, 1, 7); widths(rt, [32, 11, 13, 13, 12, 12, 20])
    rt.conditional_formatting.add("D2:D5", DataBarRule(start_type="num", start_value=0, end_type="max", color=ORANGE))
    rt["A8"] = "Tiers = out-of-fold predicted-risk quantiles (5-fold CV logistic model)."; rt["A8"].font = F(italic=True, size=8, color="666666")
    # ---------------- Assumptions_ROI ----------------
    ar = wb.create_sheet("Assumptions_ROI")
    ar["A1"] = "ROI scenario - ILLUSTRATIVE ASSUMPTIONS (edit blue cells)"; ar["A1"].font = F(bold=True, size=13, color=NAVY)
    inputs = [("Cost per 30-day readmission (USD)", ROI_DEFAULTS["readmit_cost"], "Assumption: order of magnitude of US all-payer readmission cost (AHRQ HCUP); replace with hospital-specific cost."),
              ("Intervention cost per enrolled patient (USD)", ROI_DEFAULTS["program_cost"], "Assumption: nurse call + 7-day follow-up + med reconciliation; replace with actual."),
              ("Relative risk reduction in enrolled patients", ROI_DEFAULTS["rel_risk_reduction"], "Assumption: conservative effect for transitional-care bundles; validate with pilot / literature."),
              ("Index discharges in scenario", ROI_DEFAULTS["per_discharges"], "Scaling base (per 10,000 diabetic discharges).")]
    for i, (l, v, n) in enumerate(inputs, 3):
        ar.cell(i, 1, l).font = F(size=10); c = ar.cell(i, 2, v); c.font = F(color="0000FF", bold=True); ar.cell(i, 3, n).font = F(italic=True, size=8, color="666666")
    ar["B5"].number_format = "0%"; ar["B3"].number_format = ar["B4"].number_format = '"$"#,##0'; ar["B6"].number_format = "#,##0"
    header(ar, 9, ["Strategy", "Enrolled", "Readmits in enrolled", "Readmits avoided", "Gross savings", "Program cost", "Net savings", "ROI (x)", "Break-even cost / enrolled"])
    for k, (name, end) in enumerate([("Tier 1 only", 2), ("Tiers 1-2", 3), ("Tiers 1-3", 4), ("All discharges", 5)]):
        r = 10 + k
        ar.cell(r, 1, name)
        ar.cell(r, 2, f"=$B$6*SUM(Risk_Tiers!$E$2:$E${end})").number_format = "#,##0"
        ar.cell(r, 3, f"=$B$6*SUMPRODUCT(Risk_Tiers!$E$2:$E${end},Risk_Tiers!$D$2:$D${end})").number_format = "#,##0.0"
        ar.cell(r, 4, f"=C{r}*$B$5").number_format = "#,##0.0"
        ar.cell(r, 5, f"=D{r}*$B$3").number_format = '"$"#,##0'; ar.cell(r, 6, f"=B{r}*$B$4").number_format = '"$"#,##0'
        ar.cell(r, 7, f"=E{r}-F{r}").number_format = '"$"#,##0;[Red]-"$"#,##0'; ar.cell(r, 8, f"=IF(F{r}=0,0,E{r}/F{r})").number_format = "0.00"
        ar.cell(r, 9, f"=IF(B{r}=0,0,E{r}/B{r})").number_format = '"$"#,##0'
    style_body(ar, 10, 13, 1, 9); widths(ar, [46, 14, 20, 16, 15, 15, 15, 10, 22])
    ar['A15'] = 'Break-even cost / enrolled = maximum programme cost per patient at which net savings = 0 (a design target, not a finding).'; ar['A15'].font = F(italic=True, size=8, color='666666')
    ar.conditional_formatting.add("G10:G13", ColorScaleRule(start_type="min", start_color="F8CBAD", end_type="max", end_color="C6EFCE"))
    # ---------------- Executive Summary ----------------
    es = wb.create_sheet("Executive Summary", 0); es.sheet_view.showGridLines = False
    es["A1"] = "30-Day Readmission among Diabetic Inpatients - Executive Summary"; es["A1"].font = F(bold=True, size=16, color=NAVY)
    banner = ("DATA: " + prov["data_source"] + (" - illustrative only; re-run pipeline with internet for real UCI results" if prov.get("is_synthetic") else " - public, de-identified"))
    es["A2"] = banner; es["A2"].font = F(bold=True, size=9, color="C00000" if prov.get("is_synthetic") else "2E7D32")
    es["A3"] = "Last refreshed: (run macro RefreshSummary)"; es["B3"] = None; es["A3"].font = F(italic=True, size=9, color="666666")
    es["A5"] = "Key metric"; es["B5"] = "Value"; header(es, 5, ["Key metric", "Value"])
    kpis = [("Cohort size (unique patients)", "=Cohort_Metrics!C2", "#,##0"), ("30-day readmissions", "=Cohort_Metrics!D2", "#,##0"),
            ("Overall 30-day readmission rate", "=Cohort_Metrics!E2", "0.0%"), ("Tier 1 (top 10% risk) readmission rate", "=Risk_Tiers!D2", "0.0%"),
            ("Tier 1 lift vs cohort average", "=Risk_Tiers!F2", "0.00x"), ("% of readmissions in Tiers 1-2", "=SUM(Risk_Tiers!G2:G3)", "0.0%"),
            ("Net savings, Tiers 1-2 (per 10k discharges; illustrative)", "=Assumptions_ROI!G11", '"$"#,##0'),
            ("HIGH-priority strata (index >= 1.25)", '=COUNTIF(Cohort_Metrics!G2:G200,"HIGH")', "0")]
    for i, (l, f, nf) in enumerate(kpis, 6):
        es.cell(i, 1, l).font = F(size=10); c = es.cell(i, 2, f); c.number_format = nf; c.font = F(bold=True, size=11, color=ORANGE)
    es.conditional_formatting.add("B9", DataBarRule(start_type="num", start_value=0, end_type="num", end_value=0.3, color=ORANGE))
    es["A15"] = "Top risk-increasing drivers (adjusted odds ratio, 95% CI)"; es["A15"].font = F(bold=True, size=11, color=NAVY)
    header(es, 16, ["Driver", "aOR", "CI low", "CI high"])
    for k in range(5):
        r, s = 17 + k, 2 + k
        es.cell(r, 1, f"=Odds_Ratios!A{s}"); es.cell(r, 2, f"=Odds_Ratios!B{s}").number_format = "0.00"
        es.cell(r, 3, f"=Odds_Ratios!C{s}").number_format = "0.00"; es.cell(r, 4, f"=Odds_Ratios!D{s}").number_format = "0.00"
    style_body(es, 17, 21, 1, 4); widths(es, [52, 14, 10, 10, 4, 12, 12, 12])
    ch = BarChart(); ch.type = "col"; ch.title = "30-day readmission rate by risk tier"; ch.style = 10
    ch.add_data(Reference(rt, min_col=4, min_row=1, max_row=5), titles_from_data=True); ch.set_categories(Reference(rt, min_col=1, min_row=2, max_row=5))
    ch.legend = None; ch.height, ch.width = 7.5, 13; ch.series[0].graphicalProperties.solidFill = ORANGE
    es.add_chart(ch, "F5")
    wb.move_sheet("Executive Summary", offset=0)
    out_path = Path(out_path); out_path.parent.mkdir(exist_ok=True, parents=True); wb.save(out_path); print("saved", out_path)

if __name__ == "__main__":
    main()
