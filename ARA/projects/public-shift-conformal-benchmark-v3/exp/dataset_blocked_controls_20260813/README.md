# Dataset-blocked matched-control sensitivity

This supplemental analysis addresses two design concerns in the earlier benchmark:
the exchangeable negative controls must be implementation-matched, and repeated
seeds, calibration draws, shifts, and records must not be presented as independent
biomedical datasets.

It consumes the fully outcome- and feature-blind source/target role experiment from
`source_role_outcome_blind_20260725`. Target pool and test roles are disjoint, and
their assignment does not read outcomes or features. At the primary 0.90 nominal
coverage and 10% labeled-target budget, the analysis matches 60 shift--seed pairs,
averages the 20 target calibration draws within each pair, averages five seeds
within each of 12 dataset-specific shifts, averages shifts within each dataset,
and finally gives the three datasets equal weight. It reports descriptive results
only; it does not calculate a p-value by treating lower-level repetitions as
independent samples from a larger population of datasets.

Run from the project root:

```bash
python exp/dataset_blocked_controls_20260813/run.py
python exp/dataset_blocked_controls_20260813/verify.py
```

The analysis took 0.05 seconds in the recorded environment. Equal-dataset coverage
was 0.90087 for the exchangeable in-domain control, 0.80689 for source calibration
on shifted targets, and 0.90009 after 10% target Mondrian recalibration. Thus the
shift change was -0.09398 and the target-recalibration change was +0.09320, with a
+0.09415 mean-set-size cost. Target coverage differed from the matched in-domain
control by -0.00078.

The repair remained positive in every dataset and every leave-one-dataset-out
analysis. Across the three leave-one-out analyses, the source shift change ranged
from -0.11824 to -0.05640, the repair from +0.05581 to +0.11790, and the target
minus control difference from -0.00141 to -0.00033. At nominal coverage levels
0.95, 0.90, and 0.80, shifted-target Mondrian coverage was 0.94961, 0.90009, and
0.79981; the corresponding in-domain controls were 0.95093, 0.90127, and 0.80114.

These are benchmark-specific descriptive results. Three public datasets are not
enough to estimate a universal distribution of health datasets, and leave-one-out
stability does not remove within-dataset record overlap or turn the study into a
clinical validation. The result supports the narrower claim that the observed
repair is not driven by one of the three benchmark datasets.

Key files:

- `run.py`: hierarchical aggregation and role/provenance validation.
- `verify.py`: independent reconstruction of shift, dataset, and equal-dataset means.
- `primary_pair_metrics.csv`: 60 matched shift--seed rows.
- `primary_shift_metrics.csv`: 12 rows after seed averaging.
- `primary_dataset_metrics.csv`: three highest-level dataset rows.
- `leave_one_dataset_out.csv`: three dataset-omission summaries.
- `multi_alpha_dataset_summary.csv`: 0.95/0.90/0.80 controls and target results.
- `results.json`: design, results, validation, hashes, and environment.
- `validation_receipt.json`: independent PASS receipt.
