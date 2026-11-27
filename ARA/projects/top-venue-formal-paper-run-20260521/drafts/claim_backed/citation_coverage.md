# Citation Coverage And Reference Audit

Audit status: `verified`.
Live lookup: enabled. Require live verification: yes.
Reference backends: crossref, openalex, dblp, arxiv_semantic_scholar, curated.

| Metric | Value |
| --- | --- |
| Declared references | 22 |
| Cited references | 15 |
| Missing citations | 0 |
| Unused candidate references | 7 |
| Duplicate keys | 0 |
| Live verified/corrected | 22 |

## Reference Rows

| Key | Status | Cited | Coverage | Issues |
| --- | --- | --- | --- | --- |
| `peng2011reproducible` | `verified` / `verified` | yes | computational reproducibility, artifact-backed claims | none |
| `stodden2010enabling` | `corrected` / `corrected` | yes | open research artifacts, reproducible science | Year mismatch: bib=2010, actual=2009 |
| `sandve2013ten` | `verified` / `verified` | yes | reproducibility checklist, computational workflow practice | none |
| `rule2019ten` | `verified` / `verified` | yes | notebook sharing, analysis reproducibility | none |
| `wilkinson2016fair` | `verified` / `verified` | candidate-only | FAIR data, data stewardship | none |
| `goble2020fair` | `verified` / `verified` | candidate-only | FAIR workflows, workflow metadata | none |
| `gil2007workflows` | `verified` / `verified` | yes | scientific workflows, execution provenance | none |
| `moreau2011opm` | `verified` / `verified` | yes | provenance, execution lineage | none |
| `boettiger2015docker` | `verified` / `verified` | yes | containerization, environment capture | none |
| `davison2012automated` | `verified` / `verified` | yes | experiment context, automated provenance capture | none |
| `zaharia2018mlflow` | `verified` / `verified` | yes | experiment tracking, ML lifecycle | none |
| `greff2017sacred` | `verified` / `verified` | yes | experiment tracking, configuration capture | none |
| `sculley2015hidden` | `verified` / `verified` | candidate-only | ML systems risk, technical debt | none |
| `mitchell2019modelcards` | `verified` / `verified` | yes | model documentation, reporting standards | none |
| `gebru2021datasheets` | `verified` / `verified` | yes | dataset documentation, data provenance | none |
| `bender2018datastatements` | `corrected` / `corrected` | yes | data statements, dataset context | Title similarity 0.88 — corrected to: DATA AUGMENTATION FOR NATURAL LANGUAGE PROCESSING |
| `pineau2021improving` | `verified` / `verified` | yes | ML reproducibility, artifact review | none |
| `collberg2016repeatability` | `verified` / `verified` | yes | systems repeatability, artifact evaluation | none |
| `vanschoren2014openml` | `verified` / `verified` | candidate-only | benchmark registry, open ML datasets | none |
| `amershi2019software` | `verified` / `verified` | candidate-only | ML engineering, production ML systems | none |
| `henderson2018deep` | `verified` / `verified` | candidate-only | experimental reporting, ML benchmark variance | none |
| `joelle2019reproducibility` | `verified` / `verified` | candidate-only | experimental reporting, result disclosure | none |

## Candidate References Not Yet Cited

- `amershi2019software`
- `goble2020fair`
- `henderson2018deep`
- `joelle2019reproducibility`
- `sculley2015hidden`
- `vanschoren2014openml`
- `wilkinson2016fair`

## Author Action

- Verify `needs_live_verification` rows with live lookup before converting this draft into a formal manuscript.
- Delete candidate-only references that do not support the final framing.
- Add domain-specific references for datasets, baselines, metrics, and target venue positioning.
