# =============================================================================
# readmission_model.R  --  R replication of the Python pipeline (src/01-02)
# Question: which patient / hospital factors drive 30-day readmission in diabetic patients?
#
# Replicates: (1) cohort filtering  (2) Chi-square tests  (3) multivariate logistic regression
#             (aOR + 95% Wald CI, matching statsmodels)  (4) ROC / AUC via pROC
# Usage (from repo root):  Rscript r_analysis/readmission_model.R [path/to/diabetic_data.csv]
# Requires: tidyverse, broom, pROC      install.packages(c("tidyverse","broom","pROC"))
# NOTE: written to mirror src/utils.py exactly; run it after `python src/01_load_data.py`.
# =============================================================================
suppressPackageStartupMessages({ library(tidyverse); library(broom); library(pROC) })

args     <- commandArgs(trailingOnly = TRUE)
raw_path <- if (length(args) >= 1) args[1] else "data/raw/diabetic_data.csv"
dir.create("outputs", showWarnings = FALSE)

# ---- 1. Load ----------------------------------------------------------------
# "?" is the UCI missing-value marker. "None" in A1Cresult is a REAL category (test not done).
raw <- read_csv(raw_path, na = c("?", ""), show_col_types = FALSE, guess_max = 20000) %>%
  mutate(A1Cresult = replace_na(A1Cresult, "None"))

# ---- 2. Cohort ---------------------------------------------------------------
# (a) first encounter per patient (statistical independence)  (b) drop death/hospice  (c) valid gender
excluded_discharge <- c(11, 13, 14, 19, 20, 21)
cohort_raw <- raw %>%
  arrange(encounter_id) %>%
  distinct(patient_nbr, .keep_all = TRUE) %>%
  filter(!discharge_disposition_id %in% excluded_discharge,
         gender %in% c("Male", "Female"))
cat(sprintf("Raw encounters: %d | Final cohort: %d\n", nrow(raw), nrow(cohort_raw)))

# ---- 3. Feature engineering (mirrors src/utils.py) -----------------------------
icd9_group <- function(code) {
  n <- suppressWarnings(floor(as.numeric(code)))            # NA for V/E codes
  case_when(
    is.na(code)                                   ~ "Other",
    str_starts(code, "250")                       ~ "Diabetes",
    str_detect(code, "^[VE]")                     ~ "Other",
    n %in% c(390:459, 785)                        ~ "Circulatory",
    n %in% c(460:519, 786)                        ~ "Respiratory",
    n %in% c(520:579, 787)                        ~ "Digestive",
    n %in% c(580:629, 788)                        ~ "Genitourinary",
    n %in% 140:239                                ~ "Neoplasms",
    n %in% 710:739                                ~ "Musculoskeletal",
    n %in% 800:999                                ~ "Injury",
    TRUE                                          ~ "Other")
}

df <- cohort_raw %>%
  mutate(
    readmit_30d = as.integer(readmitted == "<30"),
    age_grp = case_when(age %in% c("[0-10)", "[10-20)", "[20-30)", "[30-40)") ~ "<40",
                        age %in% c("[40-50)", "[50-60)") ~ "40-59", age == "[60-70)" ~ "60-69",
                        age == "[70-80)" ~ "70-79", TRUE ~ "80+"),
    race_grp  = case_when(is.na(race) ~ "Unknown", race %in% c("Caucasian", "AfricanAmerican") ~ race, TRUE ~ "Other"),
    admit_grp = case_when(admission_type_id %in% c(1, 2, 7) ~ "Emergency/Urgent", admission_type_id == 3 ~ "Elective", TRUE ~ "Other/Unknown"),
    disch_grp = case_when(discharge_disposition_id == 1 ~ "Home", discharge_disposition_id %in% c(6, 8) ~ "Home health",
                          discharge_disposition_id %in% c(3, 4, 5, 15, 22, 23, 24, 30) ~ "Post-acute facility", TRUE ~ "Other"),
    diag_group = icd9_group(as.character(diag_1)),
    med_change = as.integer(change == "Ch"), diabetes_med = as.integer(diabetesMed == "Yes"),
    a1c_tested = as.integer(A1Cresult != "None"),
    inpatient_band = cut(number_inpatient, c(-1, 0, 1, 2, Inf), labels = c("0", "1", "2", "3+")),
    # numeric predictors: same scaling / winsorising as Python (per-10 labs, per-5 meds, visits capped at 10)
    labs10 = num_lab_procedures / 10, meds5 = num_medications / 5,
    n_out = pmin(number_outpatient, 10), n_emer = pmin(number_emergency, 10), n_inp = pmin(number_inpatient, 10)
  ) %>%
  # set reference levels (first level = reference) -- identical to CAT_SPEC in utils.py
  mutate(age_grp    = factor(age_grp,    levels = c("60-69", "<40", "40-59", "70-79", "80+")),
         gender     = factor(gender,     levels = c("Female", "Male")),
         race_grp   = factor(race_grp,   levels = c("Caucasian", "AfricanAmerican", "Other", "Unknown")),
         admit_grp  = factor(admit_grp,  levels = c("Emergency/Urgent", "Elective", "Other/Unknown")),
         disch_grp  = factor(disch_grp,  levels = c("Home", "Home health", "Post-acute facility", "Other")),
         diag_group = factor(diag_group, levels = c("Other", "Circulatory", "Diabetes", "Respiratory", "Digestive",
                                                    "Injury", "Musculoskeletal", "Genitourinary", "Neoplasms")))

cat(sprintf("30-day readmission rate: %.2f%%\n", 100 * mean(df$readmit_30d)))

# ---- 4. Chi-square tests of association ----------------------------------------
cat_vars <- c("age_grp", "gender", "race_grp", "admit_grp", "disch_grp", "diag_group", "med_change", "diabetes_med", "a1c_tested", "inpatient_band")
chi <- map_dfr(cat_vars, function(v) {
  tt <- suppressWarnings(chisq.test(table(df[[v]], df$readmit_30d)))
  tibble(variable = v, chi2 = unname(tt$statistic), dof = unname(tt$parameter), p_value = tt$p.value)
})
print(chi, n = Inf); write_csv(chi, "outputs/r_chi_square_tests.csv")

# ---- 5. Multivariate logistic regression ---------------------------------------
fit <- glm(readmit_30d ~ age_grp + gender + race_grp + admit_grp + disch_grp + diag_group +
             time_in_hospital + labs10 + num_procedures + meds5 + n_out + n_emer + n_inp + number_diagnoses +
             med_change + diabetes_med + a1c_tested,
           data = df, family = binomial(link = "logit"))

# Wald 95% CI (exp(beta +/- 1.96*SE)) so that results are directly comparable with statsmodels
or_tbl <- tidy(fit) %>%
  filter(term != "(Intercept)") %>%
  mutate(aOR = exp(estimate), ci_low = exp(estimate - 1.96 * std.error), ci_high = exp(estimate + 1.96 * std.error)) %>%
  arrange(desc(aOR))
print(or_tbl %>% select(term, aOR, ci_low, ci_high, p.value), n = Inf)
write_csv(or_tbl, "outputs/r_odds_ratios.csv")

# ---- 6. Discrimination (apparent AUC; Python script reports 5-fold CV AUC) -------
roc_obj <- roc(df$readmit_30d, fitted(fit), quiet = TRUE)
cat(sprintf("Apparent ROC-AUC (in-sample): %.3f  [95%% CI %.3f-%.3f]\n", auc(roc_obj), ci.auc(roc_obj)[1], ci.auc(roc_obj)[3]))

# ---- 7. Parity check vs Python output (if present) --------------------------------
py_path <- "outputs/logistic_regression_aOR.csv"
if (file.exists(py_path)) {
  py <- read_csv(py_path, show_col_types = FALSE) %>% select(term, aOR_py = aOR)
  cmp <- or_tbl %>% mutate(term = str_replace(term, "^(age_grp|gender|race_grp|admit_grp|disch_grp|diag_group)(.+)$", "\\1[\\2]"),
                           term = recode(term, labs10 = "num_lab_procedures", meds5 = "num_medications",
                                         n_out = "number_outpatient", n_emer = "number_emergency", n_inp = "number_inpatient")) %>%
    inner_join(py, by = "term") %>% mutate(abs_diff = abs(aOR - aOR_py))
  cat(sprintf("Parity with Python: %d terms matched, max |aOR_R - aOR_py| = %.5f\n", nrow(cmp), max(cmp$abs_diff)))
}
