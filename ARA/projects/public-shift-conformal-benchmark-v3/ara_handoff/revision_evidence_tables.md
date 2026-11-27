# Reproducibility details for ARA revision

Datasets: BRFSS n=420000, NHANES n=36943, UCI n=71515. Total n=528458.

The manuscript should explicitly enumerate the 12 non-pseudo shifts: BRFSS time_future, region_south, age_65plus, obesity, race_black_vs_white; NHANES time_future, age_65plus, obesity, race_black_vs_white; UCI age_older70, race_african_american, emergency_admission. Pseudo-random controls are exchangeability controls and should not be counted as deployment shifts.

The tables in `writing/paper/tables/` provide shift-level source-versus-target recalibration results, target calibration budget results, source baseline summaries, paired statistical tests, dataset audit, and shift protocol tables. Use these artifacts to address review requests for per-shift evidence and full quantitative reporting.
