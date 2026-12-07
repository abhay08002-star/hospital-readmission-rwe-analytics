-- 01 | (a) 30-day readmission rate by AGE BRACKET x GENDER
SELECT age_bracket, gender,
       COUNT(*)                                             AS n_patients,
       SUM(readmit_30d)                                     AS n_readmit_30d,
       ROUND(100.0 * SUM(readmit_30d) / COUNT(*), 2)        AS readmit_rate_pct,
       ROUND(100.0 * SUM(readmit_30d) / COUNT(*)
             - (SELECT 100.0 * AVG(readmit_30d) FROM cohort), 2) AS pp_vs_overall
FROM cohort
GROUP BY age_bracket, gender
ORDER BY age_bracket, gender;
