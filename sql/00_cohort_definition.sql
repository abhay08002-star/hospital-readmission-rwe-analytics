-- 00 | ANALYTIC COHORT DEFINITION (SQLite / DuckDB compatible)
-- Input table : raw_encounters (UCI diabetic_data.csv, one row per inpatient encounter)
-- Rules       : (1) first encounter per patient_nbr  (2) drop death/hospice discharges  (3) valid gender
-- Outcome     : readmit_30d = 1 when readmitted = '<30'
DROP VIEW IF EXISTS cohort;
CREATE VIEW cohort AS
WITH ranked AS (
    SELECT r.*,
           ROW_NUMBER() OVER (PARTITION BY patient_nbr ORDER BY encounter_id) AS rn
    FROM raw_encounters r
),
first_enc AS (
    SELECT * FROM ranked
    WHERE rn = 1
      AND discharge_disposition_id NOT IN (11, 13, 14, 19, 20, 21)
      AND gender IN ('Male', 'Female')
)
SELECT
    encounter_id, patient_nbr, gender, age AS age_bracket,
    time_in_hospital, number_inpatient, number_emergency, number_outpatient,
    A1Cresult AS a1c_result,
    CASE WHEN readmitted = '<30' THEN 1 ELSE 0 END AS readmit_30d,
    -- ICD-9 primary diagnosis grouping (Strack et al., 2014)
    CASE
        WHEN diag_1 LIKE '250%'                                   THEN 'Diabetes'
        WHEN diag_1 IS NULL OR diag_1 LIKE 'V%' OR diag_1 LIKE 'E%' THEN 'Other'
        WHEN CAST(SUBSTR(diag_1,1,3) AS INTEGER) BETWEEN 390 AND 459 OR CAST(SUBSTR(diag_1,1,3) AS INTEGER) = 785 THEN 'Circulatory'
        WHEN CAST(SUBSTR(diag_1,1,3) AS INTEGER) BETWEEN 460 AND 519 OR CAST(SUBSTR(diag_1,1,3) AS INTEGER) = 786 THEN 'Respiratory'
        WHEN CAST(SUBSTR(diag_1,1,3) AS INTEGER) BETWEEN 520 AND 579 OR CAST(SUBSTR(diag_1,1,3) AS INTEGER) = 787 THEN 'Digestive'
        WHEN CAST(SUBSTR(diag_1,1,3) AS INTEGER) BETWEEN 580 AND 629 OR CAST(SUBSTR(diag_1,1,3) AS INTEGER) = 788 THEN 'Genitourinary'
        WHEN CAST(SUBSTR(diag_1,1,3) AS INTEGER) BETWEEN 140 AND 239 THEN 'Neoplasms'
        WHEN CAST(SUBSTR(diag_1,1,3) AS INTEGER) BETWEEN 710 AND 739 THEN 'Musculoskeletal'
        WHEN CAST(SUBSTR(diag_1,1,3) AS INTEGER) BETWEEN 800 AND 999 THEN 'Injury'
        ELSE 'Other'
    END AS diag_group,
    CASE WHEN time_in_hospital <= 2 THEN '1-2' WHEN time_in_hospital <= 4 THEN '3-4'
         WHEN time_in_hospital <= 7 THEN '5-7' ELSE '8+' END AS los_band,
    CASE WHEN number_inpatient = 0 THEN '0' WHEN number_inpatient = 1 THEN '1'
         WHEN number_inpatient = 2 THEN '2' ELSE '3+' END AS inpatient_band,
    CASE WHEN "change" = 'Ch' THEN 'Medication changed' ELSE 'No medication change' END AS med_change_label,
    CASE WHEN A1Cresult = 'None' THEN 'Not tested' ELSE 'Tested' END AS hba1c_tested
FROM first_enc;
