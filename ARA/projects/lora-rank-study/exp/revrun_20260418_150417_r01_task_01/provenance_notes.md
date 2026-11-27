# Provenance Notes

## Why task_01 is canonical

The canonical source is `task_01` because it is the only artifact that persists concrete split files to disk and records matching metadata in `task_01/metadata.json` and `task_01/results.json`.
It materializes successful datasets `ag_news, emotion, sst2` and records explicit seeds `[42, 123, 456]` plus shots `[10, 25, 50, 100]`.
It also records failed dataset generations `banking77, financial_phrasebank, trec` through explicit error messages, which is necessary for explaining why Banking77, Financial PhraseBank, and TREC cannot be treated as successfully saved canonical splits.

## Alternative protocol candidates considered

The script inspected `task_03`, `task_04`, `task_06`, and `task_07` as protocol candidates because they define rank sweeps or validation plans in code or JSON.
`task_06` is the closest candidate for a canonical experiment grid because it is the only protocol that includes AG News and explicit ranks [2, 8, 16].
However, `task_06` uses seeds `42/43/44`, while the saved split generator uses `42/123/456`; the manifest therefore canonicalizes seeds from `task_01` and treats `task_06` seeds as non-canonical.
Tasks `task_03` and `task_04` are not canonical because they swap AG News for TREC and use the same non-canonical `42/43/44` seed family.
Task `task_07` is not canonical because it changes the backbone to GPT-2 and only covers SST-2/TREC with two seeds.

## Reconciled expected grid

The expected run grid is the intersection of:
1. Saved, successful split support from `task_01`.
2. The validation protocol structure from `task_06`.

This leaves exactly one supported dataset: `ag_news`.
Shots are `10, 50, 100` because those are the `task_06` validation sizes and they exist in `task_01`.
Seeds are `42, 123, 456` because saved split IDs from `task_01` override the conflicting `42, 43, 44` protocol seeds.
Ranks are `2, 8, 16` from `task_06`.

## Resulting audit interpretation

The reconciliation table contains 9 mismatched artifact rows because every experimental task from `task_02` through `task_10` conflicts with the reconciled canonical protocol on at least one of dataset set, seed family, backbone, or support-size coverage.
The canonical manifest contains 27 rows and all are missing because no artifact exactly matches the reconciled AG News validation grid.

## Paths

Project root: `/home/biostar/work/projects/auto-research-agent/projects/lora-rank-study/exp`
Canonical split source: `/home/biostar/work/projects/auto-research-agent/projects/lora-rank-study/exp/task_01`
Validation protocol source: `/home/biostar/work/projects/auto-research-agent/projects/lora-rank-study/exp/task_06`
