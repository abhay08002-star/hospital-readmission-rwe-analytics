# Excel + VBA automation - `Readmission_Executive_Summary.xlsx`

`.xlsx` files cannot store macros, so the macro ships as a standalone module (`RefreshSummary.bas`).
Follow these steps once to turn the workbook into a macro-enabled `.xlsm`.

## A. Save as macro-enabled workbook
1. Open `Readmission_Executive_Summary.xlsx` in desktop Excel (Windows or Mac; not Excel for the web).
2. **File -> Save As -> Excel Macro-Enabled Workbook (\*.xlsm)** -> Save.
3. If Excel blocks macros: **File -> Options -> Trust Center -> Trust Center Settings -> Macro Settings ->
   "Disable all macros with notification"**, reopen the file, click **Enable Content**.
4. If the *Developer* tab is hidden: **File -> Options -> Customize Ribbon -> tick "Developer"**.

## B. Import the macro
1. Press **Alt+F11** (Mac: Fn+Option+F11) to open the VBA editor.
2. **File -> Import File...** -> choose `excel_vba/RefreshSummary.bas`
   (alternative: *Insert -> Module*, then paste the file contents - skip the first `Attribute VB_Name` line).
3. Close the editor and save (Ctrl+S, keep `.xlsm`).

## C. Run it
- **Alt+F8 -> `RefreshSummary` -> Run**, or add a button: *Developer -> Insert -> Button (Form Control)* on the
  *Executive Summary* sheet -> draw it -> assign macro `RefreshSummary`.
- After re-running the Python pipeline, run **`ImportMetricsCsv`**, select `outputs/sql_all_strata.csv`;
  it reloads `Cohort_Metrics` and calls `RefreshSummary` automatically.

## What `RefreshSummary` does
| Step | Action |
|---|---|
| 1 | Re-writes Rate (`Readmits / Encounters`), Index vs. overall, and Priority flag formulas for every row |
| 2 | Re-applies conditional formatting: orange colour scale on rate; **HIGH** (index >= 1.25) and **WATCH** (>= 1.10) flags |
| 3 | Ranks strata with n >= 100 and writes the top 10 to `Cohort_Metrics!J:K` |
| 4 | Deletes and rebuilds the "Top segments" bar chart on *Executive Summary* |
| 5 | Stamps last-refresh time and the HIGH-priority count in `Executive Summary!B3` |

Thresholds (`HIGH_INDEX`, `WATCH_INDEX`, `MIN_N`, `TOP_N`) are constants at the top of the module.

## Troubleshooting
- *"Subscript out of range"* - the sheet names `Cohort_Metrics` / `Executive Summary` were renamed; restore them or edit the two constants.
- *Chart overlaps a table* - the chart anchors at `D22`; change `wsS.Range("D22")` in step 4.
- Macro does nothing on Mac - confirm the file is `.xlsm` and macros are enabled in *Excel -> Preferences -> Security*.

> Verification note: the macro was written and desk-checked but could not be executed in the build sandbox (no Excel).
> Test it on a copy of the workbook first.
