-- 04 | (d) MEDICATION CHANGE x HbA1c TESTING / RESULT
SELECT med_change_label, hba1c_tested, a1c_result,
       COUNT(*)                                       AS n_patients,
       SUM(readmit_30d)                               AS n_readmit_30d,
       ROUND(100.0 * SUM(readmit_30d) / COUNT(*), 2)  AS readmit_rate_pct
FROM cohort
GROUP BY med_change_label, hba1c_tested, a1c_result
ORDER BY med_change_label, hba1c_tested, a1c_result;
