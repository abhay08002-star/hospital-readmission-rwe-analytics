-- 03 | (c) LENGTH OF STAY x PRIOR INPATIENT VISITS (heat-map grid); index 100 = cohort average
SELECT los_band, inpatient_band,
       COUNT(*)                                       AS n_patients,
       SUM(readmit_30d)                               AS n_readmit_30d,
       ROUND(100.0 * SUM(readmit_30d) / COUNT(*), 2)  AS readmit_rate_pct,
       ROUND(100.0 * (1.0 * SUM(readmit_30d) / COUNT(*)) / (SELECT AVG(readmit_30d) FROM cohort), 0) AS risk_index
FROM cohort
GROUP BY los_band, inpatient_band
ORDER BY los_band, inpatient_band;
