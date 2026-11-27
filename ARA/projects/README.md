# Project workspace policy

`projects/` contains current paper workspaces, upstream evidence workspaces and
a small number of historical pipeline fixtures. The formal-paper count is not
the number of directories here; formal papers are registered explicitly in
`paper_inventory/config.json`.

Version in Git:

- research proposals, plans and compact manifests;
- experiment and figure-generation source code;
- compact JSON or Markdown summaries needed to audit a paper;
- manuscript source, bibliography and the final compiled manuscript PDF;
- every image that the LaTeX manuscript requires;
- structured internal-review and submission records.

Each active paper has one canonical manuscript under `writing/paper/`. Superseded
manuscripts that must remain auditable live under `writing/archive/` and are not
counted as separate formal papers.

Keep outside Git and publish through a support-material repository or release
when required:

- downloaded datasets and row-level CSV/JSONL tables;
- predictions, fitted models, checkpoints and numerical array dumps;
- generated experiment plots that are not used by a manuscript;
- caches, logs, temporary build products and repeated package snapshots.

Large local experiment artifacts are intentionally ignored without being
deleted from the current workstation. Before deleting local data, confirm that
the paper metadata points to a durable public support location.
