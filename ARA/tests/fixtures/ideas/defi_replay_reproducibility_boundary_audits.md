# DeFi Replay Reproducibility Boundary Audits

## Claim

Existing DeFi replay reports often prove that one historical exploit can be
reproduced on one local fork setup. The novel contribution here is to measure
where replay reproducibility fails across clients, pinned fork heights, RPC
providers, and trace-normalization choices.

## Prior-Art Contrast

Prior work and baseline replay fixtures cover transaction ordering, local fork
configuration, and artifact checklists. This idea differs by turning those
checks into a boundary audit: each case must name the baseline replay result,
the changed condition, and the smallest evidence table that explains a pass or
failure.

## Evaluation Path

Evaluate at least five public DeFi incidents with executable replay artifacts.
For each case, compare a baseline fork replay against client-version and RPC
provider variants, measure trace equivalence, record deterministic failure
classes, and publish the prior-art mapping, commands, metrics, and rerun logs.
