"""Step 2 - Descriptives, hypothesis tests, multivariate logistic regression (aOR), 5-fold stratified CV,
risk tiers, ROI scenarios, and high-resolution figures. All outputs -> outputs/."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats
from sklearn.calibration import calibration_curve
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss, roc_curve, precision_recall_curve
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from utils import (COHORT_CSV, OUT, NUM_SPEC, BIN_SPEC, design_matrix, fit_logit, roi_table, roi_sensitivity, read_provenance)

NAVY, ORANGE, GREY, TEAL = "#0B2545", "#E8751A", "#8D99AE", "#13A89E"
CAT_VARS = ["age_grp", "gender", "race_grp", "admit_grp", "disch_grp", "diag_group", "med_change", "diabetes_med", "a1c_tested", "inpatient_band"]
NUM_VARS = list(NUM_SPEC)
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False})

def descriptives_and_tests(c: pd.DataFrame):
    pos, neg = c[c.readmit_30d == 1], c[c.readmit_30d == 0]
    t1, tests = [], []
    for v in NUM_VARS:
        a, b = pos[v].astype(float), neg[v].astype(float)
        u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
        rbc = 2 * u / (len(a) * len(b)) - 1                      # rank-biserial correlation
        fmt = lambda s: f"{s.median():.0f} [{s.quantile(.25):.0f}-{s.quantile(.75):.0f}]"
        t1.append({"variable": v, "level": "median [IQR]", "readmitted_30d": fmt(a), "not_readmitted": fmt(b), "p_value": p})
        tests.append({"variable": v, "test": "Mann-Whitney U", "statistic": u, "dof": np.nan, "p_value": p,
                      "effect_size": rbc, "effect_metric": "rank-biserial r"})
    for v in CAT_VARS:
        ct = pd.crosstab(c[v], c.readmit_30d)
        chi2, p, dof, _ = stats.chi2_contingency(ct)
        v_cramer = np.sqrt(chi2 / (ct.values.sum() * (min(ct.shape) - 1)))
        tests.append({"variable": v, "test": "Chi-square", "statistic": chi2, "dof": dof, "p_value": p,
                      "effect_size": v_cramer, "effect_metric": "Cramer's V"})
        for lv in ct.index:
            n1, n0 = ct.loc[lv].get(1, 0), ct.loc[lv].get(0, 0)
            t1.append({"variable": v, "level": str(lv), "readmitted_30d": f"{n1:,} ({100*n1/len(pos):.1f}%)",
                       "not_readmitted": f"{n0:,} ({100*n0/len(neg):.1f}%)", "p_value": p if lv == ct.index[0] else np.nan})
    return pd.DataFrame(t1), pd.DataFrame(tests)

def forest_plot(t: pd.DataFrame, path, dpi=300):
    d = t[t.term != "const"].sort_values("aOR").reset_index(drop=True)
    sig = d.p_value < 0.05
    col = np.where(sig & (d.aOR > 1), ORANGE, np.where(sig, TEAL, GREY))
    fig, ax = plt.subplots(figsize=(9, 0.32 * len(d) + 1.6))
    y = np.arange(len(d))
    ax.hlines(y, d.ci_low, d.ci_high, color=col, lw=2)
    ax.scatter(d.aOR, y, color=col, zorder=3, s=36)
    ax.axvline(1, color="black", lw=1, ls="--")
    ax.set_xscale("log"); ax.set_yticks(y); ax.set_yticklabels(d.label, fontsize=8)
    ax.set_xlabel("Adjusted odds ratio (log scale) with 95% CI")
    ax.set_title("Drivers of 30-day readmission - multivariate logistic regression", loc="left", fontsize=11, color=NAVY, weight="bold")
    ax.text(0.99, 0.01, "orange: risk-increasing (p<0.05)   teal: protective (p<0.05)   grey: n.s.", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=7, color="#444")
    fig.tight_layout(); fig.savefig(path, dpi=dpi); plt.close(fig)

def cross_validate(X, y, seed=42, k=5):
    skf = StratifiedKFold(k, shuffle=True, random_state=seed)
    oof, rows = np.zeros(len(y)), []
    for i, (tr, te) in enumerate(skf.split(X, y), 1):
        m = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000))
        m.fit(X.iloc[tr], y[tr]); p = m.predict_proba(X.iloc[te])[:, 1]; oof[te] = p
        top = p >= np.quantile(p, .9)
        rows.append({"fold": i, "roc_auc": roc_auc_score(y[te], p), "pr_auc": average_precision_score(y[te], p),
                     "brier": brier_score_loss(y[te], p), "prevalence": y[te].mean(),
                     "precision_top_decile": y[te][top].mean(), "recall_top_decile": y[te][top].sum() / y[te].sum()})
    cv = pd.DataFrame(rows)
    mean, sd = cv.drop(columns="fold").mean(), cv.drop(columns="fold").std()
    cv = pd.concat([cv, pd.DataFrame([{"fold": "mean", **mean}, {"fold": "sd", **sd}])], ignore_index=True)
    return cv, oof

def risk_tiers(c: pd.DataFrame) -> pd.DataFrame:
    r = c.risk_score.rank(pct=True, method="first")
    c["risk_tier"] = np.select([r > .9, r > .7, r > .4], ["Tier 1 - High (top 10%)", "Tier 2 - Elevated (next 20%)", "Tier 3 - Moderate (next 30%)"], "Tier 4 - Low (bottom 40%)")
    g = c.groupby("risk_tier").agg(n=("readmit_30d", "size"), readmits=("readmit_30d", "sum"), avg_predicted_pct=("risk_score", "mean")).reset_index()
    g["tier"] = g.risk_tier.str[:6]
    g["pct_cohort"] = 100 * g.n / g.n.sum(); g["rate_pct"] = 100 * g.readmits / g.n
    g["avg_predicted_pct"] *= 100
    g["lift"] = g.rate_pct / (100 * c.readmit_30d.mean()); g["pct_readmits_captured"] = 100 * g.readmits / g.readmits.sum()
    return g.sort_values("tier").reset_index(drop=True)

def other_figures(c, y, oof, out, dpi=300):
    # calibration
    fp, mp = calibration_curve(y, oof, n_bins=10, strategy="quantile")
    fig, ax = plt.subplots(figsize=(5.5, 5)); lim = max(fp.max(), mp.max()) * 1.1
    ax.plot([0, lim], [0, lim], "--", color=GREY, label="Perfect calibration")
    ax.plot(mp, fp, "o-", color=ORANGE, lw=2, label="Out-of-fold (5-fold CV)")
    ax.set_xlabel("Mean predicted probability"); ax.set_ylabel("Observed 30-day readmission rate")
    ax.set_title("Calibration curve (deciles)", loc="left", color=NAVY, weight="bold"); ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(out / "calibration_curve.png", dpi=dpi); plt.close(fig)
    # ROC + PR
    fig, ax = plt.subplots(1, 2, figsize=(10, 4.4))
    f, t, _ = roc_curve(y, oof); ax[0].plot(f, t, color=NAVY, lw=2); ax[0].plot([0, 1], [0, 1], "--", color=GREY)
    ax[0].set_title(f"ROC (OOF AUC {roc_auc_score(y, oof):.3f})", loc="left", color=NAVY, weight="bold"); ax[0].set_xlabel("False positive rate"); ax[0].set_ylabel("True positive rate")
    p, r, _ = precision_recall_curve(y, oof); ax[1].plot(r, p, color=ORANGE, lw=2); ax[1].axhline(y.mean(), ls="--", color=GREY)
    ax[1].set_title(f"Precision-recall (AP {average_precision_score(y, oof):.3f}; prevalence {y.mean():.3f})", loc="left", color=NAVY, weight="bold"); ax[1].set_xlabel("Recall"); ax[1].set_ylabel("Precision")
    fig.tight_layout(); fig.savefig(out / "roc_pr_curves.png", dpi=dpi); plt.close(fig)
    # heatmap LOS x prior inpatient
    piv = c.pivot_table(index="inpatient_band", columns="los_band", values="readmit_30d", aggfunc="mean").loc[["0", "1", "2", "3+"], ["1-2", "3-4", "5-7", "8+"]] * 100
    fig, ax = plt.subplots(figsize=(6, 4.2)); im = ax.imshow(piv.values, cmap="YlOrRd")
    ax.set_xticks(range(4)); ax.set_xticklabels(piv.columns); ax.set_yticks(range(4)); ax.set_yticklabels(piv.index)
    for i in range(4):
        for j in range(4): ax.text(j, i, f"{piv.values[i, j]:.1f}%", ha="center", va="center", fontsize=9)
    ax.set_xlabel("Length of stay (days)"); ax.set_ylabel("Prior inpatient visits (12 mo.)")
    ax.set_title("30-day readmission rate heat map", loc="left", color=NAVY, weight="bold"); fig.colorbar(im, label="%")
    fig.tight_layout(); fig.savefig(out / "readmission_heatmap.png", dpi=dpi); plt.close(fig)

def tier_figure(tiers, base, out, dpi=300):
    fig, ax = plt.subplots(figsize=(6.5, 4)); b = ax.bar(tiers.tier, tiers.rate_pct, color=[ORANGE, "#F2A65A", GREY, TEAL])
    ax.axhline(base, ls="--", color="black", lw=1); ax.text(3.45, base, f"cohort avg {base:.1f}%", ha="right", va="bottom", fontsize=8)
    for r, v in zip(b, tiers.rate_pct): ax.text(r.get_x() + r.get_width() / 2, v, f"{v:.1f}%", ha="center", va="bottom", fontsize=9)
    ax.set_ylabel("30-day readmission rate (%)"); ax.set_title("Readmission rate by predicted-risk tier", loc="left", color=NAVY, weight="bold")
    fig.tight_layout(); fig.savefig(out / "risk_tier_rates.png", dpi=dpi); plt.close(fig)

def run_analysis(cohort: pd.DataFrame, out_dir=OUT, dpi=300) -> dict:
    out = Path(out_dir); out.mkdir(exist_ok=True, parents=True)
    c = cohort.copy(); y = c.readmit_30d.values
    t1, tests = descriptives_and_tests(c)
    t1.to_csv(out / "table1_descriptives.csv", index=False); tests.to_csv(out / "hypothesis_tests.csv", index=False)
    X = design_matrix(c)
    t, engine = fit_logit(X, y)
    t = t.sort_values("aOR", ascending=False).reset_index(drop=True)
    t.to_csv(out / "logistic_regression_aOR.csv", index=False)
    forest_plot(t, out / "forest_plot.png", dpi)
    cv, oof = cross_validate(X, y); cv.to_csv(out / "cv_metrics.csv", index=False)
    c["risk_score"] = oof
    tiers = risk_tiers(c); tiers.to_csv(out / "risk_tiers.csv", index=False)
    roi_table(tiers).to_csv(out / "roi_scenarios.csv", index=False); roi_sensitivity(tiers).to_csv(out / "roi_sensitivity.csv", index=False)
    c[["encounter_id", "patient_nbr", "risk_score", "risk_tier"]].to_csv(out / "cohort_scored.csv", index=False)
    other_figures(c, y, oof, out, dpi); tier_figure(tiers, 100 * y.mean(), out, dpi)
    sig = t[(t.term != "const") & (t.p_value < .05)]
    m = cv[cv.fold == "mean"].iloc[0]; sd = cv[cv.fold == "sd"].iloc[0]
    km = {**read_provenance(), "engine": engine, "n_cohort": int(len(c)), "n_readmit": int(y.sum()), "overall_rate_pct": round(100 * y.mean(), 2),
          "cv_auc_mean": round(float(m.roc_auc), 3), "cv_auc_sd": round(float(sd.roc_auc), 3), "cv_pr_auc_mean": round(float(m.pr_auc), 3),
          "top_decile_precision": round(float(m.precision_top_decile), 3), "top_decile_recall": round(float(m.recall_top_decile), 3),
          "top_risk_increasing": sig[sig.aOR > 1].head(5)[["label", "aOR", "ci_low", "ci_high", "p_value"]].to_dict("records"),
          "top_protective": sig[sig.aOR < 1].sort_values("aOR").head(3)[["label", "aOR", "ci_low", "ci_high", "p_value"]].to_dict("records")}
    (out / "key_metrics.json").write_text(json.dumps(km, indent=2, default=float))
    return km

def main():
    km = run_analysis(pd.read_csv(COHORT_CSV, keep_default_na=False, na_values=[""]))
    print(json.dumps({k: v for k, v in km.items() if k not in ("top_protective",)}, indent=1, default=float)[:1800])

if __name__ == "__main__":
    main()
