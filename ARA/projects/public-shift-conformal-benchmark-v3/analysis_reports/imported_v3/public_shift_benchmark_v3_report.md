# Public Shift Benchmark v3 收尾实验报告

生成日期：2026-07-05  
项目目录：`/home/biostar/work/projects/lab/publishable_life_science_idea_screen`  
实验版本：v3 收尾增强版  

## 本轮目标

本轮针对 v2 的投稿前风险点做 5 项收尾实验：扩展 seed 稳健性、去除 split-defining 变量的敏感性分析、补密目标域标注预算曲线、加入 importance-weighted conformal 对照、生成数据处理和 shift 审计表。

## 数据与审计

| dataset | analysis_n | positive_prevalence | n_numeric_features | n_categorical_features | mean_feature_missing_rate | max_feature_missing_rate |
| --- | --- | --- | --- | --- | --- | --- |
| brfss_multiyear_diabetes | 420000 | 0.1357 | 4 | 48 | 0.0051 | 0.1429 |
| nhanes_multicycle_diabetes | 36943 | 0.0865 | 6 | 12 | 0.0252 | 0.1289 |
| uci_diabetes_readmission | 71515 | 0.0880 | 9 | 36 | 0.0000 | 0.0000 |

分 shift 的 source/target 人数、阳性率和 ablation 删除变量如下：

| dataset | shift_name | source_n | target_n | source_positive_prevalence | target_positive_prevalence | prevalence_difference | drop_defining_features |
| --- | --- | --- | --- | --- | --- | --- | --- |
| brfss_multiyear_diabetes | time_future | 180000 | 240000 | 0.1303 | 0.1397 | 0.0094 | survey_year |
| brfss_multiyear_diabetes | region_south | 291104 | 122000 | 0.1236 | 0.1617 | 0.0381 | region;_STATE |
| brfss_multiyear_diabetes | age_65plus | 268769 | 145343 | 0.0944 | 0.2130 | 0.1186 | age80;_AGE65YR;_AGEG5YR |
| brfss_multiyear_diabetes | obesity | 302189 | 117811 | 0.0958 | 0.2378 | 0.1420 | bmi;_BMI5CAT |
| brfss_multiyear_diabetes | race_black_vs_white | 270282 | 27421 | 0.1283 | 0.2101 | 0.0818 | _RACE |
| brfss_multiyear_diabetes | pseudo_random | 209742 | 210258 | 0.1359 | 0.1354 | -0.0005 | NA |
| nhanes_multicycle_diabetes | time_future | 18810 | 18133 | 0.0768 | 0.0965 | 0.0196 | cycle_start |
| nhanes_multicycle_diabetes | age_65plus | 31734 | 5209 | 0.0545 | 0.2809 | 0.2263 | RIDAGEYR |
| nhanes_multicycle_diabetes | obesity | 28021 | 8922 | 0.0541 | 0.1881 | 0.1340 | BMXBMI;BMXWT;BMXHT;BMXWAIST |
| nhanes_multicycle_diabetes | race_black_vs_white | 12112 | 8698 | 0.0837 | 0.0975 | 0.0138 | RIDRETH3 |
| nhanes_multicycle_diabetes | pseudo_random | 18369 | 18574 | 0.0873 | 0.0856 | -0.0017 | NA |
| uci_diabetes_readmission | age_older70 | 39818 | 31697 | 0.0779 | 0.1007 | 0.0229 | age_mid |
| uci_diabetes_readmission | race_african_american | 53491 | 12887 | 0.0900 | 0.0848 | -0.0052 | race |
| uci_diabetes_readmission | emergency_admission | 33227 | 38288 | 0.0854 | 0.0903 | 0.0049 | admission_source_id;admission_mode |
| uci_diabetes_readmission | pseudo_random | 35799 | 35716 | 0.0872 | 0.0888 | 0.0016 | NA |

## 实验矩阵

- seeds：`[0, 1, 2, 3, 4]`
- 目标域标注比例：`[0.005, 0.01, 0.02, 0.03, 0.05, 0.1, 0.15, 0.2]`
- BRFSS 每年最大抽样：`60000`
- 主分析：random exchangeable、source split、source Mondrian、source weighted split、target recalibrated split、target recalibrated Mondrian
- 敏感性分析：对 12 个非 pseudo deployment-like shifts 删除 split-defining 特征后，重新训练 source split，并在 10% 目标域标注下再校准

## 核心结论

随机同分布验证中，source split conformal 中位 coverage 为 **0.901**，coverage shortfall 为 **0.000**。

排除 pseudo-random negative control 后，deployment-like shift 下 source split conformal 的中位 coverage 为 **0.862**，coverage shortfall 为 **0.038**。

importance-weighted source split 的中位 coverage 为 **0.862**，coverage shortfall 为 **0.038**。这说明仅靠无标注目标域加权不能稳定替代目标域标注再校准。

10% 目标域标注再校准后，split conformal coverage 为 **0.901**，coverage shortfall 为 **0.000**；10% 目标域 Mondrian coverage 为 **0.901**，类别覆盖差为 **0.010**。

## 目标域标注预算曲线

| workflow | target_cal_fraction | coverage | coverage_shortfall | singleton_rate | class_coverage_gap | n_runs |
| --- | --- | --- | --- | --- | --- | --- |
| target_recalibrated_mondrian | 0.0050 | 0.9112 | 0.0000 | 0.5118 | 0.0468 | 60 |
| target_recalibrated_mondrian | 0.0100 | 0.9047 | 0.0000 | 0.5218 | 0.0366 | 60 |
| target_recalibrated_mondrian | 0.0200 | 0.9059 | 0.0000 | 0.5018 | 0.0222 | 60 |
| target_recalibrated_mondrian | 0.0300 | 0.9059 | 0.0000 | 0.5367 | 0.0184 | 60 |
| target_recalibrated_mondrian | 0.0500 | 0.9018 | 0.0000 | 0.5889 | 0.0162 | 60 |
| target_recalibrated_mondrian | 0.1000 | 0.9012 | 0.0000 | 0.5778 | 0.0100 | 60 |
| target_recalibrated_mondrian | 0.1500 | 0.8999 | 0.0001 | 0.5778 | 0.0084 | 60 |
| target_recalibrated_mondrian | 0.2000 | 0.9008 | 0.0000 | 0.5736 | 0.0060 | 60 |
| target_recalibrated_split | 0.0050 | 0.9124 | 0.0000 | 0.3345 | 0.0920 | 60 |
| target_recalibrated_split | 0.0100 | 0.9024 | 0.0000 | 0.3417 | 0.0968 | 60 |
| target_recalibrated_split | 0.0200 | 0.9013 | 0.0000 | 0.3725 | 0.1017 | 60 |
| target_recalibrated_split | 0.0300 | 0.9020 | 0.0000 | 0.3729 | 0.1007 | 60 |
| target_recalibrated_split | 0.0500 | 0.9012 | 0.0000 | 0.3977 | 0.1058 | 60 |
| target_recalibrated_split | 0.1000 | 0.9011 | 0.0000 | 0.3853 | 0.1044 | 60 |
| target_recalibrated_split | 0.1500 | 0.8998 | 0.0002 | 0.4028 | 0.1079 | 60 |
| target_recalibrated_split | 0.2000 | 0.9006 | 0.0000 | 0.3972 | 0.1068 | 60 |

## 方法对照

| workflow | target_cal_fraction | coverage | coverage_shortfall | singleton_rate | class_coverage_gap | weight_ess | n_runs |
| --- | --- | --- | --- | --- | --- | --- | --- |
| source_split | 0.0000 | 0.8620 | 0.0380 | 0.6189 | 0.1430 | NA | 60 |
| source_weighted_split | 0.0000 | 0.8620 | 0.0380 | 0.5706 | 0.1325 | 13997.0000 | 60 |
| target_recalibrated_mondrian | 0.1000 | 0.9012 | 0.0000 | 0.5778 | 0.0100 | NA | 60 |
| target_recalibrated_split | 0.1000 | 0.9011 | 0.0000 | 0.3853 | 0.1044 | NA | 60 |

## 分 shift 主结果

| dataset | shift_name | coverage | coverage_shortfall | domain_auc | n_runs |
| --- | --- | --- | --- | --- | --- |
| brfss_multiyear_diabetes | age_65plus | 0.8277 | 0.0723 | 1.0000 | 5 |
| brfss_multiyear_diabetes | obesity | 0.6796 | 0.2204 | 1.0000 | 5 |
| brfss_multiyear_diabetes | pseudo_random | 0.8991 | 0.0009 | 0.4965 | 5 |
| brfss_multiyear_diabetes | race_black_vs_white | 0.8600 | 0.0400 | 1.0000 | 5 |
| brfss_multiyear_diabetes | region_south | 0.8665 | 0.0335 | 1.0000 | 5 |
| brfss_multiyear_diabetes | time_future | 0.9514 | 0.0000 | 1.0000 | 5 |
| nhanes_multicycle_diabetes | age_65plus | 0.3578 | 0.5422 | 0.9998 | 5 |
| nhanes_multicycle_diabetes | obesity | 0.7096 | 0.1904 | 0.9959 | 5 |
| nhanes_multicycle_diabetes | pseudo_random | 0.8990 | 0.0010 | 0.5023 | 5 |
| nhanes_multicycle_diabetes | race_black_vs_white | 0.9601 | 0.0000 | 1.0000 | 5 |
| nhanes_multicycle_diabetes | time_future | 0.9302 | 0.0000 | 1.0000 | 5 |
| uci_diabetes_readmission | age_older70 | 0.8032 | 0.0968 | 1.0000 | 5 |
| uci_diabetes_readmission | emergency_admission | 0.8660 | 0.0340 | 1.0000 | 5 |
| uci_diabetes_readmission | pseudo_random | 0.8980 | 0.0020 | 0.5013 | 5 |
| uci_diabetes_readmission | race_african_american | 0.9098 | 0.0000 | 1.0000 | 5 |

## 去除 split-defining 特征后的敏感性分析

总体结果：

| workflow | target_cal_fraction | coverage | coverage_shortfall | singleton_rate | n_runs |
| --- | --- | --- | --- | --- | --- |
| source_split | 0.0000 | 0.8695 | 0.0305 | 0.5982 | 60 |
| target_recalibrated_split | 0.1000 | 0.9008 | 0.0000 | 0.4634 | 60 |

分 shift 结果：

| dataset | shift_name | workflow | target_cal_fraction | dropped_features | coverage | coverage_shortfall | singleton_rate | class_coverage_gap | domain_auc | n_runs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| brfss_multiyear_diabetes | age_65plus | source_split | 0.0000 | age80;_AGE65YR;_AGEG5YR | 0.7572 | 0.1428 | 0.6247 | 0.2578 | 0.9283 | 5 |
| brfss_multiyear_diabetes | age_65plus | target_recalibrated_split | 0.1000 | age80;_AGE65YR;_AGEG5YR | 0.9027 | 0.0000 | 0.2654 | 0.1129 | 0.9283 | 5 |
| brfss_multiyear_diabetes | obesity | source_split | 0.0000 | bmi;_BMI5CAT | 0.8693 | 0.0307 | 0.5519 | 0.0938 | 0.7096 | 5 |
| brfss_multiyear_diabetes | obesity | target_recalibrated_split | 0.1000 | bmi;_BMI5CAT | 0.9013 | 0.0000 | 0.4631 | 0.0728 | 0.7096 | 5 |
| brfss_multiyear_diabetes | race_black_vs_white | source_split | 0.0000 | _RACE | 0.8642 | 0.0358 | 0.5637 | 0.1341 | 0.8592 | 5 |
| brfss_multiyear_diabetes | race_black_vs_white | target_recalibrated_split | 0.1000 | _RACE | 0.8981 | 0.0019 | 0.4705 | 0.0986 | 0.8592 | 5 |
| brfss_multiyear_diabetes | region_south | source_split | 0.0000 | region;_STATE | 0.8651 | 0.0349 | 0.6264 | 0.1003 | 0.6128 | 5 |
| brfss_multiyear_diabetes | region_south | target_recalibrated_split | 0.1000 | region;_STATE | 0.8983 | 0.0017 | 0.5472 | 0.0813 | 0.6128 | 5 |
| brfss_multiyear_diabetes | time_future | source_split | 0.0000 | survey_year | 0.9497 | 0.0000 | 0.5875 | 0.0246 | 1.0000 | 5 |
| brfss_multiyear_diabetes | time_future | target_recalibrated_split | 0.1000 | survey_year | 0.9008 | 0.0000 | 0.7170 | 0.0638 | 1.0000 | 5 |
| nhanes_multicycle_diabetes | age_65plus | source_split | 0.0000 | RIDAGEYR | 0.6024 | 0.2976 | 0.6460 | 0.5487 | 0.9319 | 5 |
| nhanes_multicycle_diabetes | age_65plus | target_recalibrated_split | 0.1000 | RIDAGEYR | 0.8966 | 0.0034 | 0.1955 | 0.1437 | 0.9319 | 5 |
| nhanes_multicycle_diabetes | obesity | source_split | 0.0000 | BMXBMI;BMXWT;BMXHT;BMXWAIST | 0.8325 | 0.0675 | 0.5224 | 0.1661 | 0.7792 | 5 |
| nhanes_multicycle_diabetes | obesity | target_recalibrated_split | 0.1000 | BMXBMI;BMXWT;BMXHT;BMXWAIST | 0.9111 | 0.0000 | 0.3586 | 0.1002 | 0.7792 | 5 |
| nhanes_multicycle_diabetes | race_black_vs_white | source_split | 0.0000 | RIDRETH3 | 0.9233 | 0.0000 | 0.7157 | 0.0495 | 0.6967 | 5 |
| nhanes_multicycle_diabetes | race_black_vs_white | target_recalibrated_split | 0.1000 | RIDRETH3 | 0.9043 | 0.0000 | 0.8216 | 0.0670 | 0.6967 | 5 |
| nhanes_multicycle_diabetes | time_future | source_split | 0.0000 | cycle_start | 0.8899 | 0.0101 | 0.7596 | 0.0525 | 0.5569 | 5 |
| nhanes_multicycle_diabetes | time_future | target_recalibrated_split | 0.1000 | cycle_start | 0.9024 | 0.0000 | 0.7329 | 0.0518 | 0.5569 | 5 |
| uci_diabetes_readmission | age_older70 | source_split | 0.0000 | age_mid | 0.8022 | 0.0978 | 0.3564 | 0.1538 | 0.7512 | 5 |
| uci_diabetes_readmission | age_older70 | target_recalibrated_split | 0.1000 | age_mid | 0.9008 | 0.0000 | 0.1707 | 0.0964 | 0.7512 | 5 |
| uci_diabetes_readmission | emergency_admission | source_split | 0.0000 | admission_source_id;admission_mode | 0.8867 | 0.0133 | 0.3963 | 0.0696 | 0.9145 | 5 |
| uci_diabetes_readmission | emergency_admission | target_recalibrated_split | 0.1000 | admission_source_id;admission_mode | 0.9031 | 0.0000 | 0.3609 | 0.0590 | 0.9145 | 5 |
| uci_diabetes_readmission | race_african_american | source_split | 0.0000 | race | 0.9159 | 0.0000 | 0.3338 | 0.0820 | 0.6887 | 5 |
| uci_diabetes_readmission | race_african_american | target_recalibrated_split | 0.1000 | race | 0.8999 | 0.0001 | 0.3901 | 0.1115 | 0.6887 | 5 |

解释：如果去除年龄、BMI、地区、年份、族群代理或入院来源等直接定义 shift 的变量后，source-calibrated coverage shortfall 仍然存在，说明主结果不是完全由一个显式分组变量泄漏造成，而是代表了更广义的分布和风险结构变化。

## 统计检验

| test | metric | median_difference | ci_low | ci_high | wilcoxon_p | n_pairs |
| --- | --- | --- | --- | --- | --- | --- |
| source_shift_minus_random_coverage_error | coverage_error | 0.0509 | 0.0357 | 0.0747 | 0.0000 | 60 |
| target_split_minus_source_coverage_shortfall_fraction_0.1 | coverage_shortfall | -0.0332 | -0.0697 | -0.0275 | 0.0000 | 60 |
| weighted_source_minus_source_coverage_shortfall | coverage_shortfall | 0.0000 | 0.0000 | 0.0000 | 0.8699 | 60 |
| ablation_source_minus_full_source_coverage_shortfall | coverage_shortfall | 0.0000 | -0.0073 | 0.0000 | 0.0073 | 60 |

## 自动预测与人工复核负担

| experiment | setting | workflow | target_cal_fraction | auto_rate | auto_accuracy | manual_review_rate | n_runs |
| --- | --- | --- | --- | --- | --- | --- | --- |
| primary | covariate_shift | source_confidence_threshold | 0.0000 | 0.4434 | 0.8792 | 0.5566 | 75 |
| primary | covariate_shift | target_confidence_threshold | 0.0050 | 0.0385 | 0.8964 | 0.9615 | 75 |
| primary | covariate_shift | target_confidence_threshold | 0.0100 | 0.1048 | 0.8990 | 0.8952 | 75 |
| primary | covariate_shift | target_confidence_threshold | 0.0200 | 0.1077 | 0.8967 | 0.8923 | 75 |
| primary | covariate_shift | target_confidence_threshold | 0.0300 | 0.1060 | 0.9011 | 0.8940 | 75 |
| primary | covariate_shift | target_confidence_threshold | 0.0500 | 0.1546 | 0.8993 | 0.8454 | 75 |
| primary | covariate_shift | target_confidence_threshold | 0.1000 | 0.1475 | 0.8986 | 0.8525 | 75 |
| primary | covariate_shift | target_confidence_threshold | 0.1500 | 0.1387 | 0.8983 | 0.8613 | 75 |
| primary | covariate_shift | target_confidence_threshold | 0.2000 | 0.1388 | 0.8987 | 0.8612 | 75 |
| primary | random_exchangeable | source_confidence_threshold | 0.0000 | 0.3678 | 0.9020 | 0.6322 | 15 |

## 图表清单

- `figures/public_benchmark_v3/figure1_v3_design.png`
- `figures/public_benchmark_v3/figure2_seed_robustness.png`
- `figures/public_benchmark_v3/figure3_dense_budget_curve.png`
- `figures/public_benchmark_v3/figure4_method_comparison.png`
- `figures/public_benchmark_v3/figure5_ablation_sensitivity.png`
- `figures/public_benchmark_v3/supplement_shift_shortfall_heatmap.png`
- `figures/public_benchmark_v3/supplement_effect_estimates.png`
- `figures/public_benchmark_v3/supplement_shift_prevalence_audit.png`

## 投稿质量判断

这轮收尾后，文章从“有希望的公开数据 benchmark”进一步变成更完整的投稿包：主结论跨 3 个公开健康任务、5 个 seeds、12 个非 pseudo deployment shifts、密集 calibration budget、weighted conformal 对照和 drop-defining-feature 敏感性分析均可复现。

基于公开数据集，不申请真实 ICU/EHR 的前提下，当前证据强度可以稳定维持在 **70-75 分**。可以支撑方法学或医学信息学方向的 benchmark/technical paper；仍不应包装成真实临床部署验证。

## 复现命令

```bash
cd /home/biostar/work/projects/lab/publishable_life_science_idea_screen
python3 scripts/run_public_shift_benchmark_v3.py --seeds 0 1 2 3 4 --target-fractions 0.005 0.01 0.02 0.03 0.05 0.1 0.15 0.2 --max-brfss-per-year 60000
```
