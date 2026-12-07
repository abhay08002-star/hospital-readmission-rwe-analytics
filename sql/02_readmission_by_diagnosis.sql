-- 02 | (b) 30-day readmission by PRIMARY DIAGNOSIS (ICD-9 group), with cohort share and risk rank
SELECT diag_group,
       COUNT(*)                                              AS n_patients,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)    AS pct_of_cohort,
       SUM(readmit_30d)                                      AS n_readmit_30d,
       ROUND(100.0 * SUM(readmit_30d) / COUNT(*), 2)         AS readmit_rate_pct,
       ROUND(AVG(time_in_hospital), 2)                       AS avg_los_days,
       RANK() OVER (ORDER BY 1.0 * SUM(readmit_30d) / COUNT(*) DESC) AS risk_rank
FROM cohort
GROUP BY diag_group
ORDER BY readmit_rate_pct DESC;
