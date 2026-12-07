"""OFFLINE-ONLY fallback: a synthetic stand-in that mimics the schema and rough marginals of the UCI
'Diabetes 130-US Hospitals (1999-2008)' dataset. It is NOT real patient data and results from it must
not be interpreted clinically. Used only when the UCI download is impossible."""
import numpy as np, pandas as pd
from scipy.optimize import brentq

def _p(d):
    k, v = list(d), np.array(list(d.values()), float)
    return k, v / v.sum()

def generate_synthetic(n_enc=101_766, n_pat=71_518, seed=42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    pat_ids = rng.choice(np.arange(100_000, 190_000_000), n_pat, replace=False)
    counts = np.ones(n_pat, int)
    w = rng.pareto(2.0, n_pat) + 0.1
    counts += rng.multinomial(n_enc - n_pat, w / w.sum())
    pidx = rng.permutation(np.repeat(np.arange(n_pat), counts))        # patient index per encounter (time order)
    enc_id = np.sort(rng.choice(np.arange(12_522, 443_800_000), n_enc, replace=False))
    is_rep = (pd.Series(pidx).groupby(pidx).cumcount().values > 0).astype(int)

    k, p = _p({"[0-10)": .2, "[10-20)": .7, "[20-30)": 1.6, "[30-40)": 3.7, "[40-50)": 9.5, "[50-60)": 16.8,
               "[60-70)": 22.1, "[70-80)": 25.6, "[80-90)": 17.0, "[90-100)": 2.7})
    age_p = rng.choice(k, n_pat, p=p)
    gen_p = rng.choice(["Female", "Male"], n_pat, p=[.538, .462])
    k, p = _p({"Caucasian": 75, "AfricanAmerican": 19, "Hispanic": 2, "Other": 1.5, "Asian": .6, "?": 2.2})
    race_p = rng.choice(k, n_pat, p=p)
    frail = rng.gamma(2.0, 0.5, n_pat)[pidx]
    re_p = rng.normal(0, 0.3, n_pat)[pidx]
    age, gender, race = age_p[pidx], gen_p[pidx], race_p[pidx]
    gender = np.where(rng.random(n_enc) < 3 / n_enc * 1.5, "Unknown/Invalid", gender)

    inp = np.minimum(rng.poisson(0.25 * frail * (1 + 0.8 * is_rep)), 21)
    emer = np.minimum(rng.poisson(0.15 * frail), 42)
    outp = np.minimum(rng.poisson(0.35 * frail), 42)
    los = np.clip(1 + rng.poisson(2.4 * rng.gamma(4, .25, n_enc) * (1 + .1 * (inp > 0))), 1, 14)
    nlab = np.clip(np.round(rng.normal(43 + 1.5 * (los - 4), 19)), 1, 132).astype(int)
    nproc = np.clip(rng.poisson(1.3, n_enc), 0, 6)
    nmed = np.clip(np.round(rng.normal(14 + los, 6)), 1, 80).astype(int)
    ndiag = np.clip(np.round(rng.normal(7.4 + .1 * inp, 1.9)), 1, 16).astype(int)

    k, p = _p({1: 53, 2: 18, 3: 19, 5: 5, 6: 5, 7: .05, 8: .45}); adm_t = rng.choice(k, n_enc, p=p)
    k, p = _p({1: .58, 6: .125, 3: .14, 22: .021, 2: .021, 5: .011, 4: .008, 7: .006, 18: .036, 25: .032,
               11: .016, 13: .004, 14: .004, 23: .004, 24: .002, 28: .001}); disch = rng.choice(k, n_enc, p=p)
    k, p = _p({7: 56, 1: 29, 17: 7, 4: 3, 6: 2, 2: 1, 5: .8, 3: .2}); adm_s = rng.choice(k, n_enc, p=p)

    grp, p = _p({"Circulatory": 30, "Other": 24, "Respiratory": 14, "Digestive": 9, "Diabetes": 8.5, "Injury": 7,
                 "Musculoskeletal": 5, "Genitourinary": 5, "Neoplasms": 3})
    g = rng.choice(grp, n_enc, p=p)
    ranges = {"Circulatory": (390, 459), "Respiratory": (460, 519), "Digestive": (520, 579), "Genitourinary": (580, 629),
              "Neoplasms": (140, 239), "Musculoskeletal": (710, 739), "Injury": (800, 999)}
    diag = np.empty(n_enc, object)
    for name in grp:
        m = g == name
        if name == "Diabetes":
            diag[m] = rng.choice(["250", "250.01", "250.02", "250.6", "250.8", "250.13", "250.42"], m.sum())
        elif name == "Other":
            diag[m] = rng.choice(["V57", "V58", "E909", "780", "276", "789", "682", "799", "38", "V45", "E878", "?"], m.sum(),
                                 p=np.array([2, 1, 1, 3, 4, 1, 2, 1, 4, 1, 1, .2]) / 21.2)
        else:
            lo, hi = ranges[name]; diag[m] = rng.integers(lo, hi + 1, m.sum()).astype(str)
    if True:  # sprinkle symptom codes that map to circulatory/respiratory/digestive/GU
        sym = rng.random(n_enc) < 0.02
        diag[sym] = rng.choice(["785", "786", "787", "788"], sym.sum())

    med = rng.random(n_enc) < .77
    chg = np.where(med, rng.random(n_enc) < .60, rng.random(n_enc) < .03)
    k, p = _p({"None": 83.3, ">8": 8.1, "Norm": 4.9, ">7": 3.7}); a1c = rng.choice(k, n_enc, p=p)
    k, p = _p({"None": 94.7, "Norm": 2.6, ">200": 1.5, ">300": 1.2}); glu = rng.choice(k, n_enc, p=p)

    disch_eff = np.select([np.isin(disch, [6, 8]), np.isin(disch, [3, 4, 5, 22, 23, 24]), np.isin(disch, [2, 7, 28])],
                          [.22, .28, .12], 0.)
    diag_eff = pd.Series(g).map({"Diabetes": -.15, "Respiratory": .08, "Circulatory": .05, "Injury": -.20,
                                 "Neoplasms": .10}).fillna(0).values
    age_eff = pd.Series(age).map({"[0-10)": -.3, "[10-20)": -.2, "[20-30)": -.1, "[30-40)": -.05, "[80-90)": .06,
                                  "[90-100)": .02}).fillna(0).values
    lp = (.20 * np.minimum(inp, 10) + .08 * np.minimum(emer, 10) + .04 * np.minimum(outp, 10) + .03 * (los - 3.4)
          + .006 * (nmed - 16) + .04 * (ndiag - 7.4) + disch_eff + diag_eff + age_eff + .10 * chg + .14 * med
          - .06 * (a1c != "None") - .10 * (adm_t == 3) + .35 * is_rep + re_p)
    b0 = brentq(lambda b: (1 / (1 + np.exp(-(b + lp)))).mean() - .112, -8, 2)
    y = rng.random(n_enc) < 1 / (1 + np.exp(-(b0 + lp)))
    y &= ~np.isin(disch, [11, 13, 14])
    readm = np.where(y, "<30", np.where(rng.random(n_enc) < .39, ">30", "NO"))
    return pd.DataFrame({
        "encounter_id": enc_id, "patient_nbr": pat_ids[pidx], "race": np.where(race == "?", None, race), "gender": gender,
        "age": age, "admission_type_id": adm_t, "discharge_disposition_id": disch, "admission_source_id": adm_s,
        "time_in_hospital": los, "num_lab_procedures": nlab, "num_procedures": nproc, "num_medications": nmed,
        "number_outpatient": outp, "number_emergency": emer, "number_inpatient": inp,
        "diag_1": np.where(diag == "?", None, diag), "number_diagnoses": ndiag, "max_glu_serum": glu, "A1Cresult": a1c,
        "change": np.where(chg, "Ch", "No"), "diabetesMed": np.where(med, "Yes", "No"), "readmitted": readm})
