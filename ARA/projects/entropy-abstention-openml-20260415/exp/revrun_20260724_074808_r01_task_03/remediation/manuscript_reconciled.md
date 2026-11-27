# Abstract

Using 13 independent source clusters formed from 15 OpenML dataset views, we reassessed post-hoc calibration for entropy abstention with audited finite-sample E-AURC. None of the four prespecified calibration methods satisfied both the paired confidence-interval and Holm-adjusted evidence criteria for lower E-AURC. The result is benchmark-conditional: calibration diagnostics can improve while selective ordering remains unchanged or worsens. [source: manuscript_claim.abstract.authoritative_summary]

## Audited estimand and inference

The estimand is the unweighted mean paired calibrated-minus-raw change across 13 source clusters. Model and run repetitions are averaged inside each dataset view, and the three mfeat views contribute one combined cluster. Paired percentile confidence intervals use 10000 deterministic cluster resamples at 95% confidence. Primary lower-E-AURC tests use one-sided Pratt Wilcoxon tests and Holm correction across 4 comparisons at alpha 0.05. [source: manuscript_claim.methods.inference]

## Primary clustered results

- Temperature: paired E-AURC change -7.76815e-05, 95% CI [-0.00139931, 0.00154814], one-sided raw p=0.064, Holm-adjusted p=0.254; claim status: descriptive. [source: manuscript_claim.primary.temperature]
- Vector scaling: paired E-AURC change -0.000417426, 95% CI [-0.00144717, 0.000442782], one-sided raw p=0.271, Holm-adjusted p=0.813; claim status: descriptive. [source: manuscript_claim.primary.vector_scaling]
- Isotonic OVR: paired E-AURC change 0.000447354, 95% CI [-0.000627589, 0.00160693], one-sided raw p=0.773, Holm-adjusted p=1.000; claim status: withdrawn. [source: manuscript_claim.primary.isotonic_ovr]
- Dirichlet ODIR: paired E-AURC change 0.0018719, 95% CI [-0.000252334, 0.00484009], one-sided raw p=0.945, Holm-adjusted p=1.000; claim status: withdrawn. [source: manuscript_claim.primary.dirichlet_odir]

## Safety diagnostics

Full-data Dirichlet ODIR changed accuracy by -0.00700659 with paired 95% CI [-0.0126664, -0.00225543] and two-sided p=0.006. Accuracy, switch rate, NLL, Brier score, ECE, fixed-correctness E-AURC, and tie-expected E-AURC are treated as two-sided diagnostics rather than additional primary claims. [source: manuscript_claim.safety.dirichlet_accuracy]

## Tie sensitivity

Analytic within-tie handling changed a winner or comparison sign in 39 of 1080 audited method-score rows (3.61%). This frequency is descriptive and shows that stable input order can alter qualitative conclusions. [source: manuscript_claim.ties.frequency]

## Baselines and moderators

Fixed entropy, maximum-probability, and margin scores are reported separately from supervised out-of-fold and same-split rejectors. The fixed-score table has 4 paired summaries and the supervised table has 8 paired summaries; neither family is included in the primary Holm correction. [source: manuscript_claim.baselines.separation]
Class-count bands and the full-versus-reduced calibration-set summaries comprise 14 descriptive cells of evidence; no moderator p-values are used for claims. [source: manuscript_claim.moderators.descriptive]

## Reproducibility and scope

The immediate provenance task did not provide its promised frozen bundle, so the 18-row reproducibility table is explicitly marked as a hash-recorded legacy-cache fallback. No network access, model retraining, or unaudited selective metric was used for inference. [source: manuscript_claim.provenance.mode]

## Figures

- Audited risk–coverage panels: `remediation/figures/risk_coverage_audit.pdf`. [source: figure.risk_coverage_audit.calibrated_entropy_ordinary, figure.risk_coverage_audit.calibrated_entropy_fixed, figure.risk_coverage_audit.raw_fixed_scores, figure.risk_coverage_audit.supervised_rejectors]
- Tie-sensitivity panels: `remediation/figures/tie_sensitivity.pdf`. [source: figure.tie_sensitivity.changed_frequency, figure.tie_sensitivity.aurc_difference]
- Paired-effect panels: `remediation/figures/paired_effects.pdf`. [source: figure.paired_effects.primary_eaurc, figure.paired_effects.accuracy]
