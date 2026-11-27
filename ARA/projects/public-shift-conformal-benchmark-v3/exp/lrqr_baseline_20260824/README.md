# Matched LR-QR baseline extension

This experiment adds one recent learned-threshold comparator to the frozen
public-health deployment-shift benchmark. It independently reproduces the
empirical likelihood-ratio-regularized quantile-regression (LR-QR) objective
and the three-fold gradient-norm regularization selection described by Joshi
et al. (NeurIPS 2025).

Each of the 60 shift--seed pairs contributes five deterministic problems. A
problem reuses the earlier matched draw of 300 labeled source observations and
300 unlabeled target-pool observations, adds a disjoint draw of 300 unlabeled
source observations, and retains the same untouched labeled target test set.
No target-pool or target-test label enters fitting or hyperparameter selection.

The linear threshold class uses a source-fitted tabular encoding followed by a
whitened PCA fitted only to the 300 unlabeled source observations. At most 50
source-supported components are retained. This restriction avoids unsupported
target-only categorical directions and makes the finite-sample optimization
well posed; it is an implementation choice, not part of a claim that the
authors' software was executed. The public author repository available during
implementation contained only a README, so the objective and selection rule
were implemented independently from the paper.

At 90% nominal coverage, equal-dataset aggregation gives LR-QR coverage
0.934960, mean prediction-set size 1.728987, and absolute class-coverage gap
0.076312. Mean coverage across the 12 shifts ranges from 0.793836 to 0.997173,
and the largest shift-level class gap is 0.265974. All 300 problems select the
lower endpoint of the paper-prescribed ten-value grid, 0.079370. These results
are descriptive and do not establish universal validity under deployment
shift.

Run `python run.py` to reconstruct the experiment. Run `python verify.py` to
rebuild all feature maps and prediction sets from the frozen inputs and saved
parameters. The verifier checks inputs, draws, role separation, final
objectives and gradients, metrics, aggregation, and cross-validation
selection. It does not rerun the optimizer trajectory.

