"""Step 6 - 7-slide ZS-style consulting deck with python-pptx (numbers pulled from outputs/)."""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt
from utils import OUT, ROOT, COHORT_CSV, ROI_DEFAULTS

NAVY, ORANGE, GREY, LIGHT, TEAL, RED = (RGBColor.from_string(x) for x in ("0B2545", "E8751A", "5C6B7A", "F2F4F8", "13A89E", "C00000"))
WHITE = RGBColor(255, 255, 255)
FONT = "Calibri"

def tb(sl, x, y, w, h, paras, size=14, color=NAVY, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, bullet=False):
    s = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tf = s.text_frame; tf.word_wrap = True
    tf.vertical_anchor = anchor; tf.margin_left = tf.margin_right = Inches(0.05); tf.margin_top = tf.margin_bottom = Inches(0.03)
    paras = [paras] if isinstance(paras, str) else paras
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); para.alignment = align; para.space_after = Pt(6 if len(paras) > 1 else 0)
        runs = p if isinstance(p, list) else [(p, {})]
        for text, o in runs:
            r = para.add_run(); r.text = ("\u2022  " if bullet and runs[0][0] == text else "") + text
            f = r.font; f.name = FONT; f.size = Pt(o.get("size", size)); f.bold = o.get("bold", bold); f.color.rgb = o.get("color", color)
    return s

def rect(sl, x, y, w, h, fill, line=None):
    s = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid(); s.fill.fore_color.rgb = fill
    if line: s.line.color.rgb = line
    else: s.line.fill.background()
    s.shadow.inherit = False
    return s

def frame(prs, title, n, src, synthetic):
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    tb(sl, 0.6, 0.35, 12.1, 1.0, title, size=24, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    rect(sl, 0.65, 1.38, 1.2, 0.05, ORANGE)
    tb(sl, 0.6, 7.0, 10.8, 0.3, src, size=9, color=GREY)
    tb(sl, 12.1, 7.0, 0.7, 0.3, str(n), size=9, color=GREY, align=PP_ALIGN.RIGHT)
    if synthetic:
        t = tb(sl, 10.3, 0.08, 2.9, 0.28, "SYNTHETIC DEMO DATA", size=9, bold=True, color=WHITE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        t.fill.solid(); t.fill.fore_color.rgb = RED
    return sl

def table(sl, x, y, w, rows, colw, size=11, rowh=0.4, hdr_fill=NAVY):
    gs = sl.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(rowh * len(rows)))
    t = gs.table
    tblPr = gs._element.graphic.graphicData.tbl.tblPr; tblPr.set("bandRow", "0"); tblPr.set("firstRow", "0")
    for j, cw in enumerate(colw): t.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        t.rows[i].height = Inches(rowh)
        for j, v in enumerate(row):
            c = t.cell(i, j); c.text = ""; c.margin_left = c.margin_right = Inches(0.08); c.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = c.text_frame.paragraphs[0]; r = p.add_run(); r.text = str(v); r.font.name = FONT; r.font.size = Pt(size)
            c.fill.solid()
            if i == 0: c.fill.fore_color.rgb = hdr_fill; r.font.color.rgb = WHITE; r.font.bold = True
            else: c.fill.fore_color.rgb = LIGHT if i % 2 else WHITE; r.font.color.rgb = NAVY
    return t

def col_chart(sl, x, y, w, h, cats, vals, title, color=ORANGE, hi=None):
    cd = CategoryChartData(); cd.categories = cats; cd.add_series("Rate", vals)
    ch = sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd).chart
    ch.has_legend = False; ch.has_title = True; ch.chart_title.text_frame.text = title
    tp = ch.chart_title.text_frame.paragraphs[0]; tp.runs[0].font.size = Pt(12); tp.runs[0].font.bold = True; tp.runs[0].font.name = FONT; tp.runs[0].font.color.rgb = NAVY
    pl = ch.plots[0]; pl.gap_width = 60; pl.has_data_labels = True; dl = pl.data_labels
    dl.number_format = '0.0"%"'; dl.number_format_is_linked = False; dl.position = XL_LABEL_POSITION.OUTSIDE_END; dl.font.size = Pt(11); dl.font.name = FONT
    ser = pl.series[0]; ser.format.fill.solid(); ser.format.fill.fore_color.rgb = color
    for i in range(len(vals)):
        pt = ser.points[i]; pt.format.fill.solid(); pt.format.fill.fore_color.rgb = ORANGE if (hi is None or i in hi) else RGBColor.from_string("9AA5B1")
    ch.value_axis.visible = False; ch.value_axis.has_major_gridlines = False; ch.value_axis.minimum_scale = 0
    ch.category_axis.tick_labels.font.size = Pt(11); ch.category_axis.tick_labels.font.name = FONT
    return ch

def clean(label):  # shorten driver labels
    return re.sub(r"\s*\(vs [^)]*\)", "", label)

def main(out_path=ROOT / "presentation" / "Hospital_Readmission_Client_Deck.pptx"):
    m = json.loads((OUT / "key_metrics.json").read_text()); syn = m["is_synthetic"]
    tiers = pd.read_csv(OUT / "risk_tiers.csv"); roi = pd.read_csv(OUT / "roi_scenarios.csv"); flow = pd.read_csv(OUT / "cohort_flow.csv")
    q2 = pd.read_csv(OUT / "sql_q2_diagnosis.csv"); c = pd.read_csv(COHORT_CSV, keep_default_na=False, na_values=[""])
    inp = (c.groupby("inpatient_band").readmit_30d.mean() * 100).reindex(["0", "1", "2", "3+"])
    src = ("Source: " + ("SYNTHETIC stand-in generated offline (schema mimics UCI Diabetes 130-US Hospitals) - illustrative, not real results"
           if syn else "UCI ML Repository, Diabetes 130-US Hospitals (1999-2008); first encounter per patient") + f"; n = {m['n_cohort']:,}")
    top = m["top_risk_increasing"]; t1, t2 = tiers.iloc[0], tiers.iloc[1]
    cap12 = t1.pct_readmits_captured + t2.pct_readmits_captured
    prs = Presentation(); prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    # ---- 1 Title
    sl = prs.slides.add_slide(prs.slide_layouts[6]); rect(sl, 0, 0, 13.333, 7.5, NAVY); rect(sl, 0.8, 2.35, 1.5, 0.07, ORANGE)
    tb(sl, 0.8, 0.8, 11, 0.4, "DECISION ANALYTICS  |  REAL-WORLD EVIDENCE & HEOR", size=13, bold=True, color=ORANGE)
    tb(sl, 0.8, 1.2, 11.5, 1.2, "Where should we target post-discharge care to cut 30-day readmissions in diabetic patients?", size=32, bold=True, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
    tb(sl, 0.8, 2.65, 11.5, 0.5, "Hospital leadership briefing  |  Engagement scope and approach", size=16, color=RGBColor(200, 210, 225))
    scope = [("Question", "Which patient and hospital factors drive 30-day readmission, and where should interventions focus?"),
             ("Population", f"{m['n_cohort']:,} de-identified diabetic inpatients (1 index encounter per patient), 130 US hospitals, 1999-2008"),
             ("Methods", "SQL epidemiology, chi-square / Mann-Whitney tests, multivariable logistic regression (aOR), 5-fold CV risk model, ROI scenarios"),
             ("Outputs", "Risk-tier segmentation, intervention roadmap, Excel/VBA tracker, Tableau dashboard, reproducible Python + R code")]
    for i, (k, v) in enumerate(scope):
        tb(sl, 0.8, 3.5 + i * 0.72, 1.9, 0.6, k.upper(), size=12, bold=True, color=ORANGE)
        tb(sl, 2.7, 3.5 + i * 0.72, 9.8, 0.65, v, size=14, color=WHITE)
    if syn:
        t = tb(sl, 0.8, 6.75, 11.8, 0.4, "Figures in this deck come from a SYNTHETIC stand-in dataset (offline build). Re-run the pipeline online to reproduce on the real UCI data.", size=11, bold=True, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
        t.fill.solid(); t.fill.fore_color.rgb = RED

    # ---- 2 Executive summary
    sl = frame(prs, f"Focus on the top-risk 30% of discharges: they hold {cap12:.0f}% of readmissions at {t1.rate_pct:.1f}% / {t2.rate_pct:.1f}% risk vs {m['overall_rate_pct']:.1f}% average", 2, src, syn)
    b = rect(sl, 0.65, 1.65, 12.0, 1.1, LIGHT); rect(sl, 0.65, 1.65, 0.09, 1.1, ORANGE)
    tb(sl, 0.9, 1.68, 11.6, 1.05, [[("Answer: ", {"bold": True, "color": ORANGE}), (f"30-day readmission risk is concentrated. The strongest independent risk-increasing factors are: {'; '.join(clean(d['label']) for d in top[:3])}. A discharge-time risk score (CV AUC {m['cv_auc_mean']:.2f}) gives a usable gradient for enrolling the highest-risk patients first.", {})]], size=15, anchor=MSO_ANCHOR.MIDDLE)
    cols = [("1  What drives readmission", [f"{clean(d['label'])}: aOR {d['aOR']:.2f} (95% CI {d['ci_low']:.2f}-{d['ci_high']:.2f})" for d in top[:4]]),
            ("2  Where to focus", [f"Tier 1 (top 10%): {t1.rate_pct:.1f}% readmitted, {t1.lift:.2f}x average", f"Tiers 1-2 (top 30%): {cap12:.0f}% of all readmissions", "Model is modestly discriminating - use for prioritisation, not individual prognosis"]),
            ("3  What it is worth", [f"At ${ROI_DEFAULTS['program_cost']:,.0f} per enrolled patient and 15% risk reduction, Tier-1 return is {roi.iloc[0].roi_ratio:.2f}x vs {roi.iloc[3].roi_ratio:.2f}x if all discharges are enrolled", f"Break-even programme cost for Tier 1 is about ${int(roi.iloc[0].break_even_cost_per_enrolled)} per patient: design a light-touch bundle", "All ROI inputs are illustrative assumptions to be replaced with hospital data"])]
    for i, (h, items) in enumerate(cols):
        x = 0.65 + i * 4.05; rect(sl, x, 3.0, 3.85, 0.5, NAVY); tb(sl, x + 0.1, 3.0, 3.7, 0.5, h, size=14, bold=True, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
        tb(sl, x, 3.6, 3.85, 3.2, items, size=13, bullet=True)

    # ---- 3 Cohort & baseline
    hi = q2.sort_values("readmit_rate_pct"); 
    sl = frame(prs, f"Baseline: {m['overall_rate_pct']:.1f}% of diabetic patients are readmitted within 30 days, and risk rises with each prior inpatient stay", 3, src, syn)
    tb(sl, 0.65, 1.6, 5.6, 0.35, "Cohort construction (independence-preserving)", size=13, bold=True)
    table(sl, 0.65, 2.0, 5.6, [["Step", "Patients"]] + [[r.step, f"{r.n:,}"] for r in flow.itertuples()], [4.2, 1.4], size=11, rowh=0.42)
    tb(sl, 0.65, 4.4, 5.6, 2.4, [f"{m['n_readmit']:,} index discharges ({m['overall_rate_pct']:.1f}%) were followed by a readmission within 30 days.",
        f"Unadjusted rate by primary diagnosis ranges from {hi.iloc[0].readmit_rate_pct:.1f}% ({hi.iloc[0].diag_group}) to {hi.iloc[-1].readmit_rate_pct:.1f}% ({hi.iloc[-1].diag_group}); diagnosis alone is a weak lever.",
        "Only the first encounter per patient is kept; death/hospice discharges are excluded."], size=13, bullet=True)
    col_chart(sl, 6.7, 1.6, 6.0, 4.9, ["0", "1", "2", "3+"], [round(v, 2) for v in inp.values], "30-day readmission rate by prior inpatient visits (%)", hi=[3])
    tb(sl, 6.7, 6.5, 6.0, 0.4, "Unadjusted rates; see next slide for adjusted effects.", size=10, color=GREY)

    # ---- 4 Odds ratios
    sl = frame(prs, "After adjustment, utilisation history and discharge destination remain the strongest independent drivers", 4, src, syn)
    sl.shapes.add_picture(str(OUT / "forest_plot.png"), Inches(0.6), Inches(1.55), height=Inches(5.4))
    rows = [["Driver", "aOR", "95% CI", "p"]] + [[clean(d["label"]), f"{d['aOR']:.2f}", f"{d['ci_low']:.2f}-{d['ci_high']:.2f}", "<0.001" if d["p_value"] < .001 else f"{d['p_value']:.3f}"] for d in top]
    tb(sl, 5.5, 1.6, 7.2, 0.35, "Top risk-increasing factors (multivariable logistic regression)", size=13, bold=True)
    table(sl, 5.5, 2.0, 7.2, rows, [3.9, 0.8, 1.6, 0.9], size=11, rowh=0.4)
    prot = m["top_protective"]
    tb(sl, 5.5, 4.55, 7.2, 2.3, [f"aOR = adjusted odds ratio: odds of readmission relative to the reference group, holding all other model factors constant.",
        "Adjusted for age, gender, race, admission type, discharge destination, primary diagnosis, LOS, labs, procedures, medications, prior visits, diagnoses count, medication change, HbA1c testing.",
        ("Protective (p<0.05): " + "; ".join(f"{clean(d['label'])} (aOR {d['aOR']:.2f})" for d in prot)) if prot else "No factor shows a significant protective association."], size=12, bullet=True)

    # ---- 5 Segmentation
    sl = frame(prs, f"Risk tiers give a usable gradient: Tier 1 readmits at {t1.lift:.1f}x the cohort average, Tier 4 at {tiers.iloc[3].lift:.1f}x", 5, src, syn)
    col_chart(sl, 0.65, 1.6, 5.6, 4.7, [t[:6] for t in tiers.tier], [round(v, 2) for v in tiers.rate_pct], "30-day readmission rate by risk tier (%)", hi=[0, 1])
    tb(sl, 0.65, 6.3, 5.6, 0.5, "Tier 1 = top 10% predicted risk; 2 = next 20%; 3 = next 30%; 4 = bottom 40%", size=10, color=GREY)
    rows = [["Tier", "% of cohort", "Rate", "Lift", "% of readmits"]] + [[r.tier, f"{r.pct_cohort:.0f}%", f"{r.rate_pct:.1f}%", f"{r.lift:.2f}x", f"{r.pct_readmits_captured:.0f}%"] for r in tiers.itertuples()]
    table(sl, 6.7, 1.7, 6.0, rows, [1.1, 1.3, 1.0, 1.0, 1.6], size=12, rowh=0.45)
    tb(sl, 6.7, 4.2, 6.0, 2.6, [f"5-fold stratified CV: ROC-AUC {m['cv_auc_mean']:.3f} (SD {m['cv_auc_sd']:.3f}); PR-AUC {m['cv_pr_auc_mean']:.3f} vs {m['overall_rate_pct']/100:.3f} prevalence.",
        f"Top-decile precision {m['top_decile_precision']*100:.1f}%, recall {m['top_decile_recall']*100:.1f}%: a triage tool, not a diagnosis.",
        "Tiers are built from out-of-fold predictions, so rates are not inflated by in-sample fit."], size=12, bullet=True)

    # ---- 6 Roadmap & ROI
    sl = frame(prs, f"Roadmap: start with Tier 1 and a light-touch bundle; programme cost must stay below ~${int(roi.iloc[0].break_even_cost_per_enrolled)} per patient to break even", 6, src, syn)
    rows = [["Wave", "Intervention", "Target segment", "Success KPI"],
            ["1  (0-3 mo)", "48-72h post-discharge nurse call; medication reconciliation; follow-up visit booked before discharge", "Tier 1 (top 10%)", f"Tier-1 30-day rate below {t1.rate_pct:.1f}% baseline"],
            ["2  (3-9 mo)", "Transitional-care handoff with post-acute and home-health partners; escalation pathway for patients with repeated admissions", "Tiers 1-2; post-acute / home-health discharges; 2+ prior inpatient stays", "7-day follow-up completion >= 80%"],
            ["3  (9-18 mo)", "Embed risk score in EHR discharge workflow; diabetes self-management and HbA1c / medication optimisation pathway", "All discharges, tiered intensity", "Net savings per 10k discharges; AUC / calibration drift"]]
    table(sl, 0.65, 1.65, 12.0, rows, [1.4, 5.0, 3.3, 2.3], size=11, rowh=0.78)
    rr = ["Strategy (per 10,000 discharges)", "Enrolled", "Readmits avoided", "Net savings", "ROI", "Break-even $/pt"]
    rws = [rr] + [[r.strategy.replace("Enrol through ", "Through "), f"{r.enrolled_per_10k:,}", f"{r.readmissions_avoided:.0f}", (f"-${abs(r.net_savings_usd):,.0f}" if r.net_savings_usd < 0 else f"${r.net_savings_usd:,.0f}"), f"{r.roi_ratio:.2f}x", f"${r.break_even_cost_per_enrolled:,.0f}"] for r in roi.itertuples()]
    table(sl, 0.65, 4.95, 8.1, rws, [2.8, 1.0, 1.35, 1.3, 0.7, 0.95], size=10, rowh=0.36)
    tb(sl, 9.0, 4.9, 3.7, 2.0, ["ILLUSTRATIVE ASSUMPTIONS: $15,200 per readmission, $400 per enrolled patient, 15% relative risk reduction (editable in Excel).", "Targeting improves return per dollar, but only a low-cost design clears break-even."], size=11, color=GREY, bullet=True)

    # ---- 7 Limitations
    sl = frame(prs, "Findings are associations from historical data; validate locally before committing budget", 7, src, syn)
    tb(sl, 0.65, 1.65, 5.9, 0.4, "Study limitations", size=15, bold=True, color=ORANGE)
    tb(sl, 0.65, 2.1, 5.9, 4.8, ["Observational design: aORs show association, not causal effect of any intervention.",
        "Data span 1999-2008 across 130 hospitals; practice patterns, coding (ICD-9) and payer mix have changed.",
        "Readmission captured only within the same health system; out-of-system returns are missed (outcome misclassification).",
        "Limited clinical detail: no labs values beyond HbA1c category, social determinants, or post-discharge care.",
        "Only first encounters kept: results do not describe frequent-admission patients' later stays.",
        "Moderate model discrimination; ROI uses assumed cost and effect size."] + (["THIS BUILD: synthetic data - effects shown were simulated, not observed."] if syn else []), size=13, bullet=True)
    tb(sl, 6.9, 1.65, 5.8, 0.4, "Next steps", size=15, bold=True, color=ORANGE)
    tb(sl, 6.9, 2.1, 5.8, 4.8, ["Re-run on local EHR / claims data (HEOR-grade cohort, 30-day all-cause and planned-readmission exclusions).",
        "Add sensitivity analyses: competing risk of death, mixed-effects by hospital, gradient-boosted benchmark, subgroup fairness checks.",
        "Pilot Wave 1 as a stepped-wedge or matched-control study to estimate the true intervention effect.",
        "Replace ROI assumptions with local costs, payer penalties and bundle price.",
        "Operationalise: Tableau dashboard + Excel tracker for monthly monitoring and recalibration."], size=13, bullet=True)
    out_path = Path(out_path); out_path.parent.mkdir(exist_ok=True, parents=True); prs.save(out_path); print("saved", out_path)

if __name__ == "__main__":
    main()
