# Tableau Public Dashboard Spec - "Who gets readmitted within 30 days, and where do we intervene?"

**Data files (this folder)**
| File | Grain | Use |
|---|---|---|
| `hospital_readmission_tableau_extract.csv` | 1 row = 1 unique patient (first encounter; ~70k rows) | KPI cards, heat map, filters |
| `forest_plot_data.csv` | 1 row = 1 model term (aOR, 95% CI, p) | Forest plot |

> Each file states its source in the `data_source` column. If it says *SYNTHETIC*, the extract came from the offline
> fallback - re-run `python run_all.py` with internet access to publish real UCI numbers.

## 1. Connect
1. Tableau Public (Desktop) -> **Connect -> Text file** -> `hospital_readmission_tableau_extract.csv`.
2. Data Source tab: confirm `readmit_30d`, `record_count`, `time_in_hospital`, `number_*`, `risk_score` are **Number**; rest **String**.
3. Add `forest_plot_data.csv` as a **separate data source** (do not join - different grain).
4. Right-click dimension fields -> *Default Properties -> Aliases / rename* to Title Case (e.g. `risk_tier` -> **Risk Tier**).

## 2. Calculated fields (main extract)
```
Readmission Rate      = SUM([Readmit 30d]) / SUM([Record Count])
Patients              = SUM([Record Count])
Readmissions          = SUM([Readmit 30d])
Risk Index (vs avg)   = [Readmission Rate] / (TOTAL(SUM([Readmit 30d])) / TOTAL(SUM([Record Count])))
Tier 1 Rate           = SUM(IF STARTSWITH([Risk Tier],"Tier 1") THEN [Readmit 30d] END)
                        / SUM(IF STARTSWITH([Risk Tier],"Tier 1") THEN [Record Count] END)
Tier 1-2 Capture %    = SUM(IF STARTSWITH([Risk Tier],"Tier 1") OR STARTSWITH([Risk Tier],"Tier 2") THEN [Readmit 30d] END)
                        / SUM([Readmit 30d])
```
Number formats: rates -> Percentage (1 dp); Patients/Readmissions -> Number (standard, thousands sep.).

## 3. Worksheets
**KPI cards (4 sheets, each a single text mark, no axes, no headers)**
| # | Sheet name | Measure | Label under value |
|---|---|---|---|
| 1 | `KPI_Patients` | `Patients` | Unique diabetic patients in cohort |
| 2 | `KPI_Rate` | `Readmission Rate` | 30-day readmission rate |
| 3 | `KPI_Tier1` | `Tier 1 Rate` | Readmission rate, top-10% risk tier |
| 4 | `KPI_Capture` | `Tier 1-2 Capture %` | Share of readmissions in top-30% risk |

Drag the measure to **Text**, set font Tableau Semibold 28 pt, colour navy `#0B2545`; Tier 1 card in orange `#E8751A`.

**Forest plot (`Forest_Plot`, data source = `forest_plot_data.csv`)**
1. Rows: `Driver` (sort descending by `aOR`). Columns: `AVG(aOR)`; mark type **Circle**.
2. Colour: `Direction` -> Risk-increasing `#E8751A`, Protective `#13A89E`, Not significant `#8D99AE`.
3. Axis: right-click -> Edit Axis -> **Scale: Logarithmic**; add reference line at constant **1** (dashed black, label "No effect").
4. Right-click axis -> *Add Reference Line* -> **Band**, Scope **Per Cell**, **From = Minimum `ci_low`**, **To = Maximum `ci_high`**,
   fill light grey, no label. This draws each 95% CI.
5. Tooltip: `<Driver>: aOR <AVG(aOR)>  (95% CI <MIN(ci_low)> - <MAX(ci_high)>), p = <MIN(p_value)>`.

**Readmission heat map (`Heatmap_LOS_Inpatient`)**
Columns `Los Band` (order 1-2, 3-4, 5-7, 8+); Rows `Inpatient Band` (0, 1, 2, 3+); Mark **Square**; Colour = `Readmission Rate`
(sequential orange, centred on cohort average); Label = `Readmission Rate`; Detail = `Patients`. Tooltip adds `Risk Index (vs avg)`.

**Supporting views (optional but recommended)**: `Rate_by_Diagnosis` (bar of `Diag Group` vs `Readmission Rate`, sorted) and
`Rate_by_RiskTier` (columns `Risk Tier`).

## 4. Interactive filters (apply to all sheets using the main extract)
Right-click each filter -> **Apply to Worksheets -> Selected Worksheets** (exclude `Forest_Plot`, which is model-level).
| Filter | Field | Control |
|---|---|---|
| Age group | `Age Grp` | Multiple values (list) |
| Gender | `Gender` | Single value (slider/dropdown) |
| Primary diagnosis | `Diag Group` | Multiple values (dropdown) |
| Discharge destination | `Disch Grp` | Multiple values (list) |
| Admission type | `Admit Grp` | Multiple values (list) |
| Risk tier | `Risk Tier` | Single value (list) |
| HbA1c testing | `Hba1c Tested` | Single value (list) |
| Medication change | `Med Change Label` | Single value (list) |

Add **Highlight/Filter actions**: *Dashboard -> Actions -> Add Action -> Filter*: source `Heatmap_LOS_Inpatient` -> target all sheets, run on **Select**.

## 5. Dashboard layout (size: Fixed, 1400 x 900 px)
```
+--------------------------------------------------------------------------+
| TITLE: 30-Day Readmission in Diabetic Inpatients     [data source note]  |
+------------+------------+------------+------------+----------------------+
| KPI_Patients| KPI_Rate  | KPI_Tier1  | KPI_Capture|  Filters (vertical   |
+------------+------------+------------+------------+  container, right,   |
|  Forest_Plot (left, ~45% width)   | Heatmap_LOS_   |  220 px wide)       |
|                                   | Inpatient      |                     |
+-----------------------------------+----------------+                     |
|  Rate_by_Diagnosis                | Rate_by_RiskTier|                    |
+-----------------------------------+----------------+---------------------+
| Footer: Source: UCI Diabetes 130-US Hospitals (1999-2008); methods in README |
+--------------------------------------------------------------------------+
```
Use tiled layout containers; titles on every sheet are action statements (e.g. "Readmission risk climbs with prior inpatient stays").

## 6. Publish to Tableau Public
1. **File -> Save to Tableau Public As...** -> sign in (free account) -> name: `Hospital Readmission RWE Dashboard`.
2. Tableau Public data is public: only upload this de-identified public dataset. Confirm *Allow others to download* is as you wish.
3. When the browser opens, check filters/actions on the web, then copy the URL into the repo README.
4. Check on mobile preview; add a device layout (Phone) if desired.

## 7. QA checklist
- Cohort total equals `outputs/cohort_flow.csv` final row; overall rate equals `outputs/key_metrics.json`.
- Forest plot values equal `outputs/logistic_regression_aOR.csv`.
- Tier 1 rate > overall rate; heat-map corner (3+ prior inpatient, 8+ days) is the darkest cell.
