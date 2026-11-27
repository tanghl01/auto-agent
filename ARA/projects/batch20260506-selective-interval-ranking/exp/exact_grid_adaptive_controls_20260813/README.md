# Exact-grid adaptive threshold controls

This run replaces binary floating-point threshold construction with integer grid
units `0,...,20`. A displayed threshold is `unit/20`, and the accepted count at
unit `j` is the reverse cumulative score-bin count from `j` through `20`, so a
score equal to a threshold is included exactly.

The run generates 50,000 fresh paired calibration trials for each of the six
scenario-by-sample-size base cells. It applies the existing eleven-method
adaptive engine and adds paired Bonferroni, Holm, fixed high-to-low sequence,
pilot-ordered sequence, and grid-matched SGR comparisons. The adapted SGR path
is retained only as an empirical heuristic: its five visited pointwise bounds do
not establish familywise control for a label-adaptive visited sequence.

Run `python run.py` and then `python verify.py`. The verifier reconstructs the
integer-bin counts, population quantities, comparator actions, and SGR visits
from the declared inputs and writes `validation_receipt.json`.
