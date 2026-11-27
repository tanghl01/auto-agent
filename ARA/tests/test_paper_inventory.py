import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from paper_inventory.inventory import build_inventory


class PaperInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def write(self, relative: str, content: str = "") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_discovers_and_groups_canonical_papers(self) -> None:
        self.write(
            "paper/theory-note/latex/main.tex",
            r"\documentclass{article}\title{A \textbf{Verified} Result}\author[1]{Ada Lovelace}\author{Grace Hopper}\begin{document}\end{document}",
        )
        self.write("paper/theory-note/latex/main.pdf", "%PDF fixture")
        self.write(
            "paper/theory-note/latex/llm_self_review_current.json",
            json.dumps({"scores": {"overall": 7.5, "clarity": 8}}),
        )
        self.write(
            "paper/theory-note/submission_readiness_current.json",
            json.dumps({"ready_for_submission": True, "target_journal": "Journal of Graph Theory"}),
        )
        self.write(
            "projects/applied-study/writing/paper/main.tex",
            r"\documentclass{article}\title{Applied Study}\begin{document}\end{document}",
        )
        self.write("projects/applied-study/writing/paper/main.pdf", "%PDF fixture")
        self.write("projects/applied-study/writing/paper_cn/main.tex", r"\documentclass{article}\title{中文稿}")
        self.write("projects/applied-study/writing/cover_letter_jss.md", "target only")
        self.write(
            "projects/applied-study/writing/reviews/llm_self_review_run_1/run_1/raw_response.txt",
            "transient review response",
        )
        self.write(
            "projects/applied-study/writing/revisions/last_raw_review_response.txt",
            "transient latest raw response",
        )
        self.write(
            "projects/applied-study/writing/reviews/llm_self_review_run_1/aggregate.json",
            json.dumps(
                {
                    "scores": {"overall": {"mean": 6.4}, "clarity": {"mean": 7.0}},
                    "publishability_votes": {"blocking_reasons": ["Needs one more check."]},
                }
            ),
        )
        self.write("存档/old/writing/paper/main.tex", r"\documentclass{article}\title{Old}")

        payload = build_inventory(self.root, config={"papers": {}})

        self.assertEqual(payload["summary"]["total"], 2)
        by_root = {paper["root_path"]: paper for paper in payload["papers"]}
        theory = by_root["paper/theory-note"]
        self.assertEqual(theory["title"], "A Verified Result")
        self.assertEqual(theory["self_review"]["score"], 7.5)
        self.assertEqual(theory["submission"]["status"], "ready_to_submit")
        self.assertEqual(theory["target_journal"]["name"], "Journal of Graph Theory")
        self.assertEqual(theory["authors"]["names"], ["Ada Lovelace", "Grace Hopper"])
        self.assertEqual(theory["authors"]["status"], "declared")

        applied = by_root["projects/applied-study"]
        self.assertEqual(applied["submission"]["status"], "drafting")
        self.assertEqual(applied["submission"]["source"], "automatic")
        self.assertEqual(applied["target_journal"]["name"], "Journal of Systems and Software")
        self.assertEqual(len(applied["manuscript"]["variants"]), 1)
        self.assertEqual(applied["self_review"]["score"], 6.4)
        self.assertEqual(applied["self_review"]["kind"], "triple_llm_self_review")
        self.assertEqual(applied["self_review"]["dimensions"], {"clarity": 7.0})
        self.assertEqual(applied["self_review"]["blocking_reason"], "Needs one more check.")
        self.assertEqual(len(applied["review_files"]), 1)
        self.assertEqual(applied["review_files"][0]["kind"], "selected_self_review")

    def test_normalizes_latex_title_linebreaks_and_inline_math_delimiters(self) -> None:
        self.write(
            "projects/group-paper/writing/paper/main.tex",
            r"""\documentclass{article}
\title{Power-Value Closure:\\
An Exponent-Eight \(2\)-Group Classification}
\begin{document}\end{document}
""",
        )
        self.write("projects/group-paper/writing/paper/main.pdf", "%PDF fixture")
        config = {
            "papers": {
                "projects/group-paper": {
                    "paper_id": "20260730mathgroup0001",
                    "project_name": "group-paper",
                    "created_at": "2026-07-30",
                    "domain": "math",
                    "subdomain": "group",
                    "record_status": "final_manuscript",
                    "title": "Power-Value Closure: An Exponent-Eight 2-Group Classification",
                    "title_history": [],
                }
            }
        }

        paper = build_inventory(self.root, config=config)["papers"][0]

        self.assertEqual(
            paper["title"],
            "Power-Value Closure: An Exponent-Eight 2-Group Classification",
        )
        self.assertNotIn(
            "主稿标题与注册标题不一致，请更新 title 和 title_history",
            paper["needs_attention"],
        )

    def test_merges_an_upstream_project_without_losing_traceability(self) -> None:
        for relative, title in (
            ("projects/source-project/writing/paper/main.tex", "Source Draft"),
            ("paper/submission-copy/latex/main.tex", "Submission Copy"),
        ):
            self.write(relative, rf"\documentclass{{article}}\title{{{title}}}")
        config = {
            "papers": {
                "projects/source-project": {"merge_into": "paper/submission-copy"},
            }
        }

        payload = build_inventory(self.root, config=config)

        self.assertEqual(payload["summary"]["total"], 1)
        self.assertEqual(payload["papers"][0]["root_path"], "paper/submission-copy")
        self.assertEqual(payload["papers"][0]["related_roots"], ["projects/source-project"])

    def test_latex_bibliography_build_output_is_not_support_evidence(self) -> None:
        self.write(
            "projects/bibliography-paper/writing/paper/main.tex",
            r"\documentclass{article}\title{Bibliography Paper}",
        )
        self.write("projects/bibliography-paper/writing/paper/main.pdf", "%PDF fixture")
        self.write("projects/bibliography-paper/writing/paper/references.bib", "@book{source}")
        self.write("projects/bibliography-paper/writing/paper/main.bbl", "generated bibliography")

        paper = build_inventory(self.root, config={"papers": {}})["papers"][0]
        references = next(
            item for item in paper["support"]["items"] if item["key"] == "references"
        )

        self.assertEqual(
            references["evidence"],
            ["projects/bibliography-paper/writing/paper/references.bib"],
        )

    def test_submission_facts_and_na_support_come_from_manual_config(self) -> None:
        self.write(
            "projects/manual-paper/writing/paper/main.tex",
            r"\documentclass{article}\title{Manual Paper}\begin{document}\end{document}",
        )
        self.write("projects/manual-paper/writing/paper/main.pdf", "%PDF fixture")
        config = {
            "papers": {
                "projects/manual-paper": {
                    "authors": ["Researcher A", "Researcher B"],
                    "target_journal": "Target Journal",
                    "self_review": {"score": 8, "label": "作者组自评"},
                    "submission": {
                        "status": "under_review",
                        "journal": "Actual Journal",
                        "submitted_by": "Researcher A",
                        "submitted_at": "2026-07-01",
                        "rounds": [{"round": 1, "decision": "pending"}],
                    },
                    "support": {
                        "publication": {
                            "mode": "zenodo_only",
                            "status": "published",
                            "zenodo": {
                                "environment": "production",
                                "concept_doi": "10.5281/zenodo.1234",
                                "version_doi": "10.5281/zenodo.1235",
                                "version": "1.0.0",
                            },
                        },
                        "items": {
                            "data_or_results": {"status": "not_applicable", "note": "theory"},
                            "code_or_proof": "not_applicable",
                        },
                    },
                }
            }
        }

        paper = build_inventory(self.root, config=config)["papers"][0]

        self.assertEqual(paper["submission"]["status"], "under_review")
        self.assertEqual(paper["submission"]["source"], "manual")
        self.assertEqual(paper["submission"]["submitted_by"], "Researcher A")
        self.assertEqual(paper["authors"]["names"], ["Researcher A", "Researcher B"])
        self.assertEqual(paper["authors"]["source"], "paper_inventory/config.json")
        self.assertEqual(paper["authors"]["status"], "manual")
        self.assertEqual(paper["self_review"]["score"], 8.0)
        statuses = {item["key"]: item["status"] for item in paper["support"]["items"]}
        self.assertEqual(statuses["data_or_results"], "not_applicable")
        self.assertEqual(statuses["public_release"], "complete")
        self.assertEqual(paper["support"]["publication"]["mode"], "zenodo_only")
        self.assertEqual(paper["support"]["publication"]["status"], "published")
        self.assertEqual(paper["support"]["publication"]["zenodo"]["version_doi_url"], "https://doi.org/10.5281/zenodo.1235")

    def test_manual_author_array_preserves_family_given_name_as_one_person(self) -> None:
        self.write(
            "projects/manual-authors/writing/paper/main.tex",
            r"\documentclass{article}\title{Manual Authors}\author{Anonymous author(s)}",
        )
        config = {
            "defaults": {
                "authors": [
                    {
                        "name": "Doe, Jane",
                        "name_zh": "简·多伊",
                        "affiliation_ids": ["lab"],
                    }
                ],
                "affiliations": [{"id": "lab", "name": "Example Lab"}],
            },
            "papers": {
                "projects/manual-authors": {
                    "authors": ["Doe, Jane"],
                }
            },
        }

        paper = build_inventory(self.root, config=config)["papers"][0]

        self.assertEqual(paper["authors"]["names"], ["Doe, Jane"])
        self.assertEqual(len(paper["authors"]["people"]), 1)
        self.assertEqual(paper["authors"]["people"][0]["display_name"], "简·多伊（Doe, Jane）")
        self.assertEqual(paper["authors"]["affiliations"][0]["name"], "Example Lab")
        self.assertEqual(paper["authors"]["status"], "manual")
        self.assertFalse(paper["authors"]["defaulted"])

    def test_manual_authors_reject_ambiguous_scalar_string(self) -> None:
        self.write(
            "projects/manual-authors/writing/paper/main.tex",
            r"\documentclass{article}\title{Manual Authors}",
        )

        with self.assertRaisesRegex(ValueError, "authors must be an array"):
            build_inventory(
                self.root,
                config={
                    "papers": {
                        "projects/manual-authors": {
                            "authors": "Doe, Jane",
                        }
                    }
                },
            )

    def test_research_record_timestamps_prefer_stable_git_source_time(self) -> None:
        self.write(
            "projects/stable-evidence/writing/paper/main.tex",
            r"\documentclass{article}\title{Stable Evidence}",
        )
        self.write("projects/stable-evidence/exp/result.json", "{}")
        self.write("projects/stable-evidence/writing/revisions/review.json", "{}")

        with patch(
            "paper_inventory.inventory._git_last_change",
            return_value={
                "commit": "a" * 40,
                "changed_at": "2026-07-01T00:00:00+00:00",
            },
        ):
            paper = build_inventory(
                self.root,
                config={"papers": {}},
            )["papers"][0]

        records = paper["research_records"]
        assert records["experiments"]["files"]
        assert records["internal_revisions"]["files"]
        self.assertEqual(
            records["experiments"]["latest_updated_at"],
            "2026-07-01T00:00:00+00:00",
        )
        self.assertEqual(
            records["internal_revisions"]["latest_updated_at"],
            "2026-07-01T00:00:00+00:00",
        )

    def test_pending_editor_decision_is_an_active_manual_status(self) -> None:
        self.write(
            "projects/pending-decision/writing/paper/main.tex",
            r"\documentclass{article}\title{Pending Decision Paper}",
        )
        config = {
            "papers": {
                "projects/pending-decision": {
                    "submission": {
                        "status": "pending_editor_decision",
                        "journal": "Example Journal",
                        "submitted_by": "Researcher A",
                    }
                }
            }
        }

        payload = build_inventory(self.root, config=config)
        paper = payload["papers"][0]

        self.assertEqual(paper["submission"]["status"], "pending_editor_decision")
        self.assertEqual(paper["submission"]["status_label"], "等待编辑决定")
        self.assertEqual(paper["submission"]["source"], "manual")
        self.assertEqual(payload["summary"]["active_submissions"], 1)

    def test_abandoned_is_a_manual_terminal_submission_status(self) -> None:
        self.write(
            "projects/abandoned-paper/writing/paper/main.tex",
            r"\documentclass{article}\title{Abandoned Paper}",
        )
        config = {
            "papers": {
                "projects/abandoned-paper": {
                    "submission": {"status": "abandoned"},
                    "submission_screening": {
                        "disposition": "abandon",
                        "reason_codes": ["negative_result"],
                        "rationale": "Negative result",
                    },
                }
            }
        }

        payload = build_inventory(self.root, config=config)
        paper = payload["papers"][0]

        self.assertEqual(paper["submission"]["status"], "abandoned")
        self.assertEqual(paper["submission"]["status_label"], "放弃投稿")
        self.assertEqual(paper["submission"]["source"], "manual")
        self.assertEqual(paper["submission_screening"]["disposition"], "abandon")
        self.assertEqual(payload["summary"]["submission_screening"], {"abandon": 1})
        self.assertEqual(payload["summary"]["active_submissions"], 0)
        self.assertEqual(paper["support"]["publication"]["mode"], "not_required")
        self.assertEqual(paper["support"]["publication"]["status"], "not_required")

    def test_abandon_screening_can_preserve_a_real_active_submission(self) -> None:
        self.write(
            "projects/no-further-investment/writing/paper/main.tex",
            r"\documentclass{article}\title{Submitted Paper With No Further Investment}",
        )
        config = {
            "papers": {
                "projects/no-further-investment": {
                    "submission": {
                        "status": "under_review",
                        "journal": "Example Journal",
                        "submitted_by": "Researcher A",
                        "submitted_at": "2026-07-01",
                    },
                    "submission_screening": {
                        "disposition": "abandon",
                        "reason_codes": [
                            "negative_result",
                            "active_submission_no_further_investment",
                        ],
                        "rationale": "Keep tracking the real review without more revision work.",
                    },
                }
            }
        }

        payload = build_inventory(self.root, config=config)
        paper = payload["papers"][0]

        self.assertEqual(paper["submission"]["status"], "under_review")
        self.assertEqual(paper["submission_screening"]["disposition"], "abandon")
        self.assertEqual(payload["summary"]["submission_screening"], {"abandon": 1})
        self.assertEqual(payload["summary"]["active_submissions"], 1)

    def test_support_publication_policy_defaults_to_zenodo_and_tracks_missing_doi(self) -> None:
        self.write(
            "projects/ready-paper/writing/paper/main.tex",
            r"\documentclass{article}\title{Ready Paper}\author{Ada Lovelace}",
        )
        self.write("projects/ready-paper/writing/paper/main.pdf", "%PDF fixture")
        config = {
            "support_publication": {
                "default_mode": "zenodo_only",
                "abandoned_mode": "not_required",
                "zenodo_environment": "sandbox",
            },
            "papers": {
                "projects/ready-paper": {
                    "target_journal": "Example Journal",
                    "submission": {"status": "ready_to_submit"},
                }
            },
        }

        payload = build_inventory(self.root, config=config)
        paper = payload["papers"][0]

        self.assertEqual(paper["support"]["publication"]["mode"], "zenodo_only")
        self.assertEqual(paper["support"]["publication"]["status"], "planned")
        self.assertEqual(paper["support"]["publication"]["zenodo"]["environment"], "sandbox")
        self.assertIn("支撑材料尚未形成 Zenodo 版本 DOI", paper["needs_attention"])
        self.assertEqual(payload["summary"]["support_publication_modes"], {"zenodo_only": 1})
        self.assertEqual(payload["summary"]["with_zenodo_doi"], 0)

    def test_github_zenodo_publication_requires_a_github_location(self) -> None:
        self.write(
            "projects/software-paper/writing/paper/main.tex",
            r"\documentclass{article}\title{Software Paper}",
        )
        config = {
            "papers": {
                "projects/software-paper": {
                    "paper_id": "20260720aillm0001",
                    "project_name": "software-paper",
                    "created_at": "2026-07-20",
                    "domain": "ai",
                    "subdomain": "llm",
                    "record_status": "final_manuscript",
                    "title": "Software Paper",
                    "title_history": [],
                    "support": {"publication": {"mode": "github_zenodo", "status": "planned"}},
                }
            }
        }

        with self.assertRaisesRegex(ValueError, "requires a GitHub repository"):
            build_inventory(self.root, config=config)

    def test_overdue_revision_deadline_is_flagged_for_attention(self) -> None:
        self.write(
            "projects/revision-paper/writing/paper/main.tex",
            r"\documentclass{article}\title{Revision Paper}",
        )
        self.write("projects/revision-paper/writing/paper/main.pdf", "%PDF fixture")
        config = {
            "papers": {
                "projects/revision-paper": {
                    "target_journal": "Test Journal",
                    "self_review": {"score": 7},
                    "submission": {
                        "status": "major_revision",
                        "journal": "Test Journal",
                        "submitted_by": "Researcher A",
                        "submitted_at": "2026-01-01",
                        "current_round": 1,
                        "rounds": [
                            {
                                "round": 1,
                                "decision": "major_revision",
                                "due_at": "2000-01-01",
                            }
                        ],
                    },
                }
            }
        }

        paper = build_inventory(self.root, config=config)["papers"][0]

        self.assertIn(
            "返修期限已过（2000-01-01），请立即确认期刊系统状态并处理返修",
            paper["needs_attention"],
        )

    def test_defaults_authors_and_external_research_records_are_indexed(self) -> None:
        self.write(
            "projects/evidence-paper/writing/paper/main.tex",
            """\\documentclass{article}
\\title{Evidence Paper}
\\author{%\n  Zhipeng Chen\\affil{1} and Jingyi Zhan\\affil{1}\n}
""",
        )
        self.write("projects/evidence-paper/pipeline_status.json", json.dumps({"state": "completed"}))
        self.write("projects/evidence-paper/exp/execution_report.json", json.dumps({"task_count": 3}))
        self.write("projects/evidence-paper/writing/revisions/round_1/review.json", json.dumps({"score": 6}))
        self.write("external-runs/run_1/task_events.jsonl", "{}\n")
        self.write("external-runs/reviews/internal_review.json", json.dumps({"score": 7}))
        config = {
            "defaults": {
                "submitter_policy": "second_author",
                "metadata_source_paper_id": "20260706aihealth0001",
                "authors": [
                    {"name": "Zhipeng Chen", "name_zh": "陈智鹏", "affiliation_ids": ["lab"]},
                    {"name": "Jingyi Zhan", "name_zh": "詹静怡", "affiliation_ids": ["lab"]},
                ],
                "affiliations": [{"id": "lab", "name": "Example Lab"}],
                "funding": [{"statement": "Supported by Example Fund."}],
            },
            "evidence_repositories": {"external": "external-runs"},
            "papers": {
                "projects/evidence-paper": {
                    "paper_id": "20260706aihealth0001",
                    "project_name": "evidence-paper",
                    "created_at": "2026-07-06",
                    "domain": "ai",
                    "subdomain": "health",
                    "record_status": "final_manuscript",
                    "title": "Evidence Paper",
                    "title_history": [],
                    "evidence_sources": [
                        {
                            "repository": "external",
                            "path": ".",
                            "relationship": "upstream_experiments",
                            "label": "External research run",
                        }
                    ],
                }
            },
        }

        paper = build_inventory(self.root, config=config)["papers"][0]

        self.assertEqual(paper["authors"]["names"], ["Zhipeng Chen", "Jingyi Zhan"])
        self.assertEqual(paper["authors"]["people"][1]["name_zh"], "詹静怡")
        self.assertEqual(paper["authors"]["affiliations"][0]["name"], "Example Lab")
        self.assertEqual(paper["authors"]["funding"][0]["statement"], "Supported by Example Fund.")
        self.assertEqual(paper["submission"]["submitted_by"], "詹静怡")
        self.assertEqual(paper["submission"]["submitted_by_source"], "second_author")
        self.assertGreaterEqual(paper["research_records"]["generation"]["count"], 1)
        self.assertGreaterEqual(paper["research_records"]["experiments"]["count"], 2)
        self.assertGreaterEqual(paper["research_records"]["internal_revisions"]["count"], 2)
        self.assertTrue(any(
            source["repository"] == "external"
            for source in paper["research_records"]["source_roots"]
        ))

    def test_comma_separated_authors_ignore_affiliation_lines(self) -> None:
        self.write(
            "projects/authored-paper/writing/paper/main.tex",
            r"""\documentclass{article}
\title{Authored Paper}
\author{Zhipeng Chen\affil{1,}\textsuperscript{*}, Qisheng Wang\affil{1}, and Yan Feng\textsuperscript{*}\\[0.3em]
\small Shanghai Dianji University, Shanghai, China\\
\small \textsuperscript{*}Corresponding authors}
""",
        )
        config = {
            "papers": {
                "projects/authored-paper": {
                    "paper_id": "20260722mathgraph0001",
                    "project_name": "authored-paper",
                    "created_at": "2026-07-22",
                    "domain": "math",
                    "subdomain": "graph",
                    "record_status": "final_manuscript",
                    "title": "Authored Paper",
                    "title_history": [],
                }
            }
        }

        paper = build_inventory(self.root, config=config)["papers"][0]

        self.assertEqual(
            paper["authors"]["names"],
            ["Zhipeng Chen", "Qisheng Wang", "Yan Feng"],
        )
        self.assertFalse(paper["authors"]["anonymous"])

    def test_family_given_author_names_remain_single_entries(self) -> None:
        self.write(
            "projects/family-given-paper/writing/paper/main.tex",
            r"""\documentclass{article}
\title{Family Given Paper}
\author{Doe, Jane\affil{1,} and Smith, John\affil{1}}
""",
        )

        paper = build_inventory(
            self.root,
            config={"papers": {"projects/family-given-paper": {}}},
        )["papers"][0]

        self.assertEqual(paper["authors"]["names"], ["Doe, Jane", "Smith, John"])

    def test_existing_anonymous_authors_and_submitter_remain_unknown(self) -> None:
        self.write(
            "projects/blind-paper/writing/paper/main.tex",
            r"\documentclass{article}\title{Blind Paper}\author{Anonymous author(s)}",
        )
        config = {
            "defaults": {
                "submitter_policy": "second_author",
                "authors_effective_from": "2026-07-21",
                "authors": [
                    {"name": "Zhipeng Chen", "name_zh": "陈智鹏"},
                    {"name": "Jingyi Zhan", "name_zh": "詹静怡"},
                ],
            },
            "papers": {"projects/blind-paper": {"created_at": "2026-07-20"}},
        }

        paper = build_inventory(self.root, config=config)["papers"][0]

        self.assertEqual(paper["authors"]["names"], ["Anonymous author(s)"])
        self.assertEqual(paper["authors"]["manuscript_names"], ["Anonymous author(s)"])
        self.assertEqual(paper["authors"]["status"], "declared")
        self.assertFalse(paper["authors"]["defaulted"])
        self.assertIsNone(paper["submission"]["submitted_by"])

    def test_future_papers_use_default_authors_and_second_author_submitter(self) -> None:
        self.write(
            "projects/future-paper/writing/paper/main.tex",
            r"\documentclass{article}\title{Future Paper}\author{}",
        )
        config = {
            "defaults": {
                "submitter_policy": "second_author",
                "authors_effective_from": "2026-07-21",
                "authors": [
                    {"name": "Zhipeng Chen", "name_zh": "陈智鹏"},
                    {"name": "Jingyi Zhan", "name_zh": "詹静怡"},
                ],
            },
            "papers": {"projects/future-paper": {"created_at": "2026-07-21"}},
        }

        paper = build_inventory(self.root, config=config)["papers"][0]

        self.assertEqual(paper["authors"]["names"], ["Zhipeng Chen", "Jingyi Zhan"])
        self.assertEqual(paper["authors"]["status"], "defaulted")
        self.assertTrue(paper["authors"]["defaulted"])
        self.assertEqual(paper["submission"]["submitted_by"], "詹静怡")

    def test_registered_formal_papers_use_stable_ids_titles_and_update_sorting(self) -> None:
        for slug, title in (("older-paper", "Older Title"), ("newer-paper", "Newer Title")):
            self.write(
                f"projects/{slug}/writing/paper/main.tex",
                rf"\documentclass{{article}}\title{{{title}}}",
            )
            self.write(f"projects/{slug}/writing/paper/main.pdf", "%PDF fixture")
        self.write(
            "projects/unregistered/writing/paper/main.tex",
            r"\documentclass{article}\title{Unregistered}",
        )
        self.write("projects/unregistered/writing/paper/main.pdf", "%PDF fixture")
        config = {
            "require_registration": True,
            "papers": {
                "projects/older-paper": {
                    "paper_id": "20260101aillm0001",
                    "project_name": "older-paper",
                    "created_at": "2026-01-01",
                    "domain": "ai",
                    "subdomain": "llm",
                    "record_status": "final_manuscript",
                    "title": "Older Title",
                    "title_history": [],
                    "status_updated_at": "2099-01-01",
                },
                "projects/newer-paper": {
                    "paper_id": "20260102aillm0002",
                    "project_name": "newer-paper",
                    "created_at": "2026-01-02",
                    "domain": "ai",
                    "subdomain": "llm",
                    "record_status": "final_manuscript",
                    "title": "Newer Title",
                    "title_history": [
                        {
                            "title": "Initial Title",
                            "changed_at": "2026-01-03",
                            "reason": "scope update",
                        }
                    ],
                    "status_updated_at": "2099-02-01",
                },
            },
        }

        payload = build_inventory(self.root, config=config)

        self.assertEqual(payload["summary"]["total"], 2)
        self.assertEqual(payload["summary"]["registered"], 2)
        self.assertEqual([paper["id"] for paper in payload["papers"]], [
            "20260102aillm0002",
            "20260101aillm0001",
        ])
        newer = payload["papers"][0]
        self.assertEqual(newer["metadata"]["project_name"], "newer-paper")
        self.assertEqual(newer["metadata"]["title_history"][0]["title"], "Initial Title")
        self.assertEqual(
            newer["metadata"]["review_file"],
            "paper_inventory/reviews/20260102aillm0002.md",
        )
        self.assertTrue(any("unregistered" in warning for warning in payload["warnings"]))

    def test_rejects_duplicate_registered_paper_ids(self) -> None:
        config = {
            "require_registration": True,
            "papers": {
                root: {
                    "paper_id": "20260101aillm0001",
                    "project_name": root.rsplit("/", 1)[-1],
                    "created_at": "2026-01-01",
                    "domain": "ai",
                    "subdomain": "llm",
                    "record_status": "final_manuscript",
                    "title": "Title",
                    "title_history": [],
                }
                for root in ("projects/one", "projects/two")
            },
        }

        with self.assertRaisesRegex(ValueError, "duplicate paper_id"):
            build_inventory(self.root, config=config)

if __name__ == "__main__":
    unittest.main()
