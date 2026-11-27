import json
import random
import traceback
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_SEED = 42
DEFAULT_TOTAL_PROMPTS = 60
DEFAULT_DOMAINS = [
    {
        "name": "machine_learning",
        "label": "Machine Learning",
        "topics": [
            {
                "slug": "efficient_transformers",
                "title": "efficient transformer architectures",
                "summary": "methods that reduce attention cost while preserving long-context performance",
                "keywords": ["long context", "sparse attention", "linear attention", "memory efficiency"],
                "references": [
                    {
                        "title": "Sparse Routing Transformers for Long-Context Sequence Modeling",
                        "authors": ["Elena Park", "Jonas Wei", "Marta Singh"],
                        "venue": "Transactions on Machine Learning Systems",
                        "year": 2021,
                        "summary": "Introduces routing-based sparse attention to reduce quadratic computation in transformer models.",
                        "keywords": ["sparse attention", "transformers", "efficiency"],
                    },
                    {
                        "title": "Linearized Attention Kernels for Scalable Language Models",
                        "authors": ["Priya Nair", "Daniel Kim"],
                        "venue": "International Conference on Representation Learning Systems",
                        "year": 2022,
                        "summary": "Replaces softmax attention with kernel feature maps for linear-time sequence processing.",
                        "keywords": ["linear attention", "kernel methods", "language models"],
                    },
                    {
                        "title": "Segment Recurrence with Compressive Memory for Document Modeling",
                        "authors": ["Leo Martins", "Ava Cohen"],
                        "venue": "Conference on Neural Computation",
                        "year": 2020,
                        "summary": "Combines recurrence and compressed memory states to improve document-scale context handling.",
                        "keywords": ["memory", "document modeling", "long sequence"],
                    },
                    {
                        "title": "Blockwise Attention Scheduling in Large Decoder Architectures",
                        "authors": ["Nina Petrova", "Khalid Osman", "Rui Tan"],
                        "venue": "Workshop on Efficient Foundation Models",
                        "year": 2023,
                        "summary": "Studies blockwise scheduling strategies that trade compute for context coverage.",
                        "keywords": ["decoder models", "attention scheduling", "compute tradeoffs"],
                    },
                    {
                        "title": "Benchmarking Long-Range Generalization in Efficient Transformers",
                        "authors": ["Marcos Li", "Tara Bennett"],
                        "venue": "Journal of Synthetic AI Benchmarks",
                        "year": 2024,
                        "summary": "Provides an evaluation suite comparing efficient transformer variants on long-range reasoning tasks.",
                        "keywords": ["benchmark", "generalization", "efficient transformers"],
                    },
                ],
            },
            {
                "slug": "retrieval_augmented_generation",
                "title": "retrieval-augmented generation",
                "summary": "systems that ground generation in external documents through retrieval or memory access",
                "keywords": ["retrieval", "grounding", "knowledge integration", "RAG"],
                "references": [
                    {
                        "title": "Document-Grounded Decoding with Iterative Evidence Retrieval",
                        "authors": ["Hannah Moore", "Ishan Patel"],
                        "venue": "Empirical Methods in Language Systems",
                        "year": 2021,
                        "summary": "Interleaves retrieval and decoding to improve factual grounding in open-domain generation.",
                        "keywords": ["grounding", "decoding", "retrieval"],
                    },
                    {
                        "title": "Dense Memory Indexes for Open-Book Language Modeling",
                        "authors": ["Felix Romero", "Yuna Cho", "Ivy Hart"],
                        "venue": "Association for Computational Learning",
                        "year": 2022,
                        "summary": "Builds dense memory indexes that support external knowledge lookup during text generation.",
                        "keywords": ["memory index", "knowledge", "language modeling"],
                    },
                    {
                        "title": "Hybrid Sparse-Dense Retrieval for Evidence-Aware Generation",
                        "authors": ["Mei Zhang", "Owen Blake"],
                        "venue": "Conference on Applied NLP",
                        "year": 2023,
                        "summary": "Combines lexical and semantic retrieval signals to improve evidence coverage.",
                        "keywords": ["hybrid retrieval", "evidence", "semantic search"],
                    },
                    {
                        "title": "Reference Attribution Signals in Retrieval-Augmented Assistants",
                        "authors": ["Sara Flores", "Ben Thompson"],
                        "venue": "Journal of Interactive AI",
                        "year": 2024,
                        "summary": "Studies attribution markers that help models cite retrieved sources more consistently.",
                        "keywords": ["attribution", "assistants", "citations"],
                    },
                    {
                        "title": "Failure Modes of Retrieval-Augmented Generation under Noisy Corpora",
                        "authors": ["Arjun Desai", "Mila Novak"],
                        "venue": "Transactions on Trustworthy Machine Intelligence",
                        "year": 2024,
                        "summary": "Analyzes robustness failures caused by irrelevant and conflicting retrieved evidence.",
                        "keywords": ["robustness", "noise", "RAG"],
                    },
                ],
            },
            {
                "slug": "model_calibration",
                "title": "uncertainty estimation and calibration",
                "summary": "techniques that align model confidence with empirical correctness in modern predictors",
                "keywords": ["calibration", "uncertainty", "reliability", "confidence"],
                "references": [
                    {
                        "title": "Temperature Scaling Revisited for Modern Deep Classifiers",
                        "authors": ["Grace Lin", "Victor Hall"],
                        "venue": "Reliable AI Symposium",
                        "year": 2020,
                        "summary": "Re-examines post-hoc calibration across architectures and data regimes.",
                        "keywords": ["temperature scaling", "post-hoc calibration", "classification"],
                    },
                    {
                        "title": "Selective Prediction with Confidence-Aware Abstention",
                        "authors": ["Noah Reed", "Camila Ortiz"],
                        "venue": "Machine Intelligence Conference",
                        "year": 2021,
                        "summary": "Uses confidence thresholds to abstain on uncertain examples and improve reliability.",
                        "keywords": ["selective prediction", "abstention", "confidence"],
                    },
                    {
                        "title": "Distribution Shift and the Breakdown of Confidence Calibration",
                        "authors": ["Jules Bernard", "Fatima Rahman"],
                        "venue": "Journal of Robust Learning",
                        "year": 2022,
                        "summary": "Shows how calibration deteriorates under covariate and label shift conditions.",
                        "keywords": ["distribution shift", "robustness", "calibration"],
                    },
                    {
                        "title": "Ensemble Disagreement as a Proxy for Predictive Uncertainty",
                        "authors": ["Aidan Scott", "Liang Xu"],
                        "venue": "Neural Prediction Workshop",
                        "year": 2023,
                        "summary": "Compares ensemble disagreement metrics for uncertainty-aware decision systems.",
                        "keywords": ["ensembles", "uncertainty", "decision systems"],
                    },
                    {
                        "title": "Benchmarking Calibration Metrics for Foundation Model Evaluations",
                        "authors": ["Rhea Kapoor", "Thomas Yu", "Nadia Green"],
                        "venue": "Foundation Models Evaluation Forum",
                        "year": 2024,
                        "summary": "Evaluates calibration metrics for large-scale generative and discriminative models.",
                        "keywords": ["foundation models", "metrics", "evaluation"],
                    },
                ],
            },
            {
                "slug": "federated_learning",
                "title": "federated learning and privacy-preserving optimization",
                "summary": "distributed training methods that protect local data while optimizing shared models",
                "keywords": ["federated learning", "privacy", "distributed optimization", "client drift"],
                "references": [
                    {
                        "title": "Adaptive Client Weighting for Heterogeneous Federated Training",
                        "authors": ["Mason Ward", "Qi Sun"],
                        "venue": "Distributed Learning Conference",
                        "year": 2021,
                        "summary": "Balances client contributions under heterogeneous data and compute conditions.",
                        "keywords": ["heterogeneity", "client weighting", "federated training"],
                    },
                    {
                        "title": "Communication-Efficient Updates with Sketching in Federated Systems",
                        "authors": ["Sophia Bell", "Rajat Malhotra"],
                        "venue": "Journal of Networked AI",
                        "year": 2022,
                        "summary": "Uses gradient sketching to reduce uplink costs in bandwidth-constrained federated deployments.",
                        "keywords": ["communication", "sketching", "bandwidth"],
                    },
                    {
                        "title": "Differential Privacy Accounting for Cross-Device Optimization",
                        "authors": ["Ethan Price", "Mira Ali"],
                        "venue": "Privacy-Preserving ML Symposium",
                        "year": 2020,
                        "summary": "Develops privacy accounting procedures tailored to cross-device optimization.",
                        "keywords": ["differential privacy", "cross-device", "optimization"],
                    },
                    {
                        "title": "Mitigating Client Drift with Proximal Regularization in Federated Learning",
                        "authors": ["Lina Gomez", "Peter Chan"],
                        "venue": "Applied Machine Learning Review",
                        "year": 2021,
                        "summary": "Introduces regularization to stabilize local training under non-IID data.",
                        "keywords": ["client drift", "non-IID", "regularization"],
                    },
                    {
                        "title": "Secure Aggregation Benchmarks for Realistic Federated Workloads",
                        "authors": ["Yara Haddad", "Cole Martin"],
                        "venue": "Systems for Privacy Workshop",
                        "year": 2024,
                        "summary": "Benchmarks secure aggregation overheads across practical federated workloads.",
                        "keywords": ["secure aggregation", "benchmark", "systems"],
                    },
                ],
            },
        ],
    },
    {
        "name": "biomedical_nlp",
        "label": "Biomedical NLP",
        "topics": [
            {
                "slug": "clinical_entity_linking",
                "title": "clinical entity linking",
                "summary": "methods that map mentions in clinical text to standardized biomedical concepts",
                "keywords": ["entity linking", "clinical notes", "ontology mapping", "UMLS"],
                "references": [
                    {
                        "title": "Contextual Linking of Clinical Mentions to Unified Medical Concepts",
                        "authors": ["Amelia Brooks", "Wei Deng"],
                        "venue": "Clinical Language Processing Conference",
                        "year": 2021,
                        "summary": "Uses contextual encoders to resolve ambiguous clinical mentions against medical ontologies.",
                        "keywords": ["clinical mentions", "UMLS", "contextual encoders"],
                    },
                    {
                        "title": "Abbreviation-Aware Entity Normalization in Hospital Notes",
                        "authors": ["Diego Alvarez", "Nora Singh"],
                        "venue": "Biomedical Text Mining Workshop",
                        "year": 2020,
                        "summary": "Addresses abbreviation expansion and normalization for high-noise clinical shorthand.",
                        "keywords": ["abbreviations", "normalization", "hospital notes"],
                    },
                    {
                        "title": "Hierarchical Candidate Generation for Medical Concept Linking",
                        "authors": ["Paula Kim", "Rohan Gupta"],
                        "venue": "Journal of Biomedical Informatics Systems",
                        "year": 2022,
                        "summary": "Improves linking efficiency by using ontology hierarchy during candidate generation.",
                        "keywords": ["candidate generation", "ontology", "efficiency"],
                    },
                    {
                        "title": "Robust Entity Linking under Cross-Institution Documentation Shift",
                        "authors": ["Mina Elsayed", "Jack Foster"],
                        "venue": "Healthcare AI Evaluation Forum",
                        "year": 2023,
                        "summary": "Measures linking robustness across institutions with different note templates and jargon.",
                        "keywords": ["domain shift", "institutional variation", "clinical NLP"],
                    },
                    {
                        "title": "Synthetic Benchmarks for Concept Linking in Electronic Health Records",
                        "authors": ["Tess Murphy", "Ankit Rao"],
                        "venue": "Medical Data Resources Journal",
                        "year": 2024,
                        "summary": "Introduces synthetic but clinically plausible datasets for entity linking evaluation.",
                        "keywords": ["synthetic benchmark", "EHR", "evaluation"],
                    },
                ],
            },
            {
                "slug": "radiology_report_summarization",
                "title": "radiology report summarization",
                "summary": "systems that condense imaging findings into concise, clinically useful summaries",
                "keywords": ["summarization", "radiology", "findings", "impression generation"],
                "references": [
                    {
                        "title": "Finding-to-Impression Generation for Chest Imaging Reports",
                        "authors": ["Olivia Stern", "Hyun Park"],
                        "venue": "Medical Report Generation Workshop",
                        "year": 2021,
                        "summary": "Generates impression sections from findings while preserving abnormality coverage.",
                        "keywords": ["impression generation", "chest imaging", "summarization"],
                    },
                    {
                        "title": "Section-Aware Summarization of Multi-Study Radiology Narratives",
                        "authors": ["Kira Novak", "Samuel Ross"],
                        "venue": "Clinical NLP Journal",
                        "year": 2022,
                        "summary": "Uses section structure to summarize longitudinal radiology narratives.",
                        "keywords": ["section-aware", "longitudinal", "radiology"],
                    },
                    {
                        "title": "Error Taxonomy for Automated Radiology Summary Systems",
                        "authors": ["Bryce Liu", "Ananya Bose"],
                        "venue": "Trustworthy Medical AI Symposium",
                        "year": 2023,
                        "summary": "Categorizes omission, contradiction, and severity errors in generated summaries.",
                        "keywords": ["error analysis", "medical AI", "summaries"],
                    },
                    {
                        "title": "Aligning Visual Evidence and Text in Radiology Summarization",
                        "authors": ["Lauren West", "Dev Shah"],
                        "venue": "Multimodal Health Conference",
                        "year": 2024,
                        "summary": "Combines image evidence with report text to improve summary faithfulness.",
                        "keywords": ["multimodal", "faithfulness", "visual evidence"],
                    },
                    {
                        "title": "Evaluation Protocols for Clinically Safe Report Condensation",
                        "authors": ["Harper Jones", "Neil Verma"],
                        "venue": "Journal of Clinical Decision Support",
                        "year": 2024,
                        "summary": "Proposes evaluation criteria emphasizing safety-critical omissions and uncertainty phrasing.",
                        "keywords": ["evaluation", "clinical safety", "report condensation"],
                    },
                ],
            },
            {
                "slug": "ehr_temporal_reasoning",
                "title": "temporal reasoning over electronic health records",
                "summary": "models that recover event order, duration, and time-sensitive relations from patient records",
                "keywords": ["temporal reasoning", "EHR", "event extraction", "timeline reconstruction"],
                "references": [
                    {
                        "title": "Timeline Reconstruction from Longitudinal Patient Notes",
                        "authors": ["Irene Clarke", "Zhi Chen"],
                        "venue": "Temporal Clinical NLP Workshop",
                        "year": 2020,
                        "summary": "Builds patient-level timelines by aggregating event mentions across visits.",
                        "keywords": ["timelines", "patient records", "longitudinal notes"],
                    },
                    {
                        "title": "Joint Extraction of Clinical Events and Temporal Relations",
                        "authors": ["Jamal White", "Sophie Tran"],
                        "venue": "Biomedical IE Conference",
                        "year": 2021,
                        "summary": "Jointly predicts event spans and temporal relations to reduce pipeline inconsistency.",
                        "keywords": ["joint modeling", "temporal relations", "event extraction"],
                    },
                    {
                        "title": "Handling Implicit Time Expressions in Electronic Health Records",
                        "authors": ["Maya Patel", "Connor Fields"],
                        "venue": "Journal of Medical Language Engineering",
                        "year": 2022,
                        "summary": "Focuses on vague and implicit temporal phrases common in clinician-authored text.",
                        "keywords": ["implicit time", "clinical text", "normalization"],
                    },
                    {
                        "title": "Graph-Based Temporal Reasoning for Intensive Care Documentation",
                        "authors": ["Rita Long", "Ahmed Selim"],
                        "venue": "Critical Care Informatics Symposium",
                        "year": 2023,
                        "summary": "Uses graph neural representations to infer ordering and overlap of ICU events.",
                        "keywords": ["graph methods", "ICU", "temporal inference"],
                    },
                    {
                        "title": "Benchmarking Temporal Question Answering over Synthetic EHR Corpora",
                        "authors": ["Zara Phillips", "Nikhil Menon"],
                        "venue": "Healthcare QA Workshop",
                        "year": 2024,
                        "summary": "Provides synthetic benchmarks for time-sensitive reasoning tasks in EHR data.",
                        "keywords": ["question answering", "benchmark", "synthetic EHR"],
                    },
                ],
            },
            {
                "slug": "drug_drug_interaction_extraction",
                "title": "drug-drug interaction extraction",
                "summary": "approaches that identify pharmacological interactions from biomedical text and safety reports",
                "keywords": ["drug interactions", "relation extraction", "pharmacovigilance", "biomedical text"],
                "references": [
                    {
                        "title": "Relation Extraction for Drug Interaction Evidence in Clinical Narratives",
                        "authors": ["Emily Price", "Tarun Iyer"],
                        "venue": "Pharmacovigilance NLP Workshop",
                        "year": 2021,
                        "summary": "Extracts drug interaction relations from noisy clinical narratives and discharge summaries.",
                        "keywords": ["relation extraction", "clinical narratives", "drug interactions"],
                    },
                    {
                        "title": "Contrastive Sentence Encoding for DDI Detection in Scientific Abstracts",
                        "authors": ["George Lin", "Fatou Ndiaye"],
                        "venue": "Biomedical Representation Learning Forum",
                        "year": 2022,
                        "summary": "Learns discriminative sentence embeddings for interaction detection in abstracts.",
                        "keywords": ["contrastive learning", "scientific abstracts", "DDI"],
                    },
                    {
                        "title": "Label-Efficient Drug Interaction Mining with Weak Supervision",
                        "authors": ["Luca Marino", "Pooja Arora"],
                        "venue": "Data-Centric Health AI Conference",
                        "year": 2023,
                        "summary": "Uses weak supervision to reduce annotation cost in interaction extraction.",
                        "keywords": ["weak supervision", "annotation efficiency", "drug safety"],
                    },
                    {
                        "title": "Cross-Corpus Generalization for Adverse Drug Interaction Extraction",
                        "authors": ["Naomi Ellis", "Vikram Sen"],
                        "venue": "Journal of Biomedical NLP",
                        "year": 2024,
                        "summary": "Studies model robustness across corpora with different annotation guidelines.",
                        "keywords": ["generalization", "annotation shift", "adverse interactions"],
                    },
                    {
                        "title": "Knowledge-Grounded DDI Extraction with Pharmacology Ontologies",
                        "authors": ["Quinn Zhao", "Marta Silva"],
                        "venue": "Medical Knowledge Graph Workshop",
                        "year": 2024,
                        "summary": "Injects pharmacology ontology constraints into neural relation extraction.",
                        "keywords": ["knowledge grounding", "ontologies", "relation extraction"],
                    },
                ],
            },
        ],
    },
    {
        "name": "software_engineering",
        "label": "Software Engineering",
        "topics": [
            {
                "slug": "code_review_automation",
                "title": "code review automation",
                "summary": "tools that assist or partially automate defect discovery and review feedback in pull requests",
                "keywords": ["code review", "automation", "pull requests", "defect detection"],
                "references": [
                    {
                        "title": "Learning Review Comment Generation from Historical Pull Requests",
                        "authors": ["Henry Walsh", "Jia Li"],
                        "venue": "Mining Software Repositories Conference",
                        "year": 2021,
                        "summary": "Models historical review comments to suggest issue-specific feedback for new pull requests.",
                        "keywords": ["review comments", "pull requests", "learning from history"],
                    },
                    {
                        "title": "Static Analysis Prioritization for Human-in-the-Loop Code Review",
                        "authors": ["Ruby Ahmed", "Marcus Doyle"],
                        "venue": "Automated Software Engineering Symposium",
                        "year": 2022,
                        "summary": "Ranks static analysis alerts to better align with reviewer attention during code review.",
                        "keywords": ["static analysis", "prioritization", "review workflows"],
                    },
                    {
                        "title": "Reviewer Assistance with Change-Aware Defect Explanations",
                        "authors": ["Dylan Perez", "Sana Khan"],
                        "venue": "Journal of Software Quality Intelligence",
                        "year": 2023,
                        "summary": "Generates short explanations linking risky diffs to likely defect patterns.",
                        "keywords": ["defect explanations", "change-aware", "quality"],
                    },
                    {
                        "title": "Evaluating Trust in AI-Assisted Pull Request Review",
                        "authors": ["Eva Rossi", "Mohit Bansal"],
                        "venue": "Human Factors in Software Engineering",
                        "year": 2024,
                        "summary": "Measures when developers accept or ignore automated review feedback.",
                        "keywords": ["trust", "human factors", "AI assistance"],
                    },
                    {
                        "title": "Synthetic Benchmarks for Automated Reviewer Recommendation and Feedback",
                        "authors": ["Caleb Moore", "Isabel Costa"],
                        "venue": "Software Engineering Data Challenge",
                        "year": 2024,
                        "summary": "Builds synthetic review tasks for benchmarking reviewer recommendation and comment generation.",
                        "keywords": ["synthetic benchmark", "reviewer recommendation", "feedback"],
                    },
                ],
            },
            {
                "slug": "test_case_prioritization",
                "title": "test case prioritization",
                "summary": "methods that order tests to maximize early fault detection under limited budgets",
                "keywords": ["test prioritization", "regression testing", "fault detection", "coverage"],
                "references": [
                    {
                        "title": "Coverage-Guided Regression Test Prioritization Revisited",
                        "authors": ["Megan Cole", "Yusuf Ibrahim"],
                        "venue": "International Conference on Software Testing",
                        "year": 2020,
                        "summary": "Revisits statement and branch coverage heuristics under modern CI workloads.",
                        "keywords": ["coverage", "regression testing", "CI"],
                    },
                    {
                        "title": "Learning-to-Rank Historical Failures for Fast Fault Revelation",
                        "authors": ["Omar Hassan", "Stella Reed"],
                        "venue": "Empirical Software Engineering Journal",
                        "year": 2021,
                        "summary": "Uses historical failures and metadata to prioritize likely fault-revealing tests.",
                        "keywords": ["learning to rank", "historical failures", "fault revelation"],
                    },
                    {
                        "title": "Cost-Aware Test Scheduling for Continuous Integration Pipelines",
                        "authors": ["Phoebe Grant", "Arnav Kulkarni"],
                        "venue": "Continuous Software Delivery Workshop",
                        "year": 2022,
                        "summary": "Optimizes test execution ordering under time and compute constraints in CI systems.",
                        "keywords": ["cost-aware", "scheduling", "continuous integration"],
                    },
                    {
                        "title": "Flaky Test Signals as Features for Prioritization Models",
                        "authors": ["Victor Shaw", "Elise Martin"],
                        "venue": "Reliable Testing Symposium",
                        "year": 2023,
                        "summary": "Studies whether flakiness indicators help or hurt learned prioritization strategies.",
                        "keywords": ["flaky tests", "features", "prioritization"],
                    },
                    {
                        "title": "Benchmark Suites for Budgeted Test Prioritization Research",
                        "authors": ["Wendy Cho", "Patrick Young"],
                        "venue": "Software Benchmarking Review",
                        "year": 2024,
                        "summary": "Provides curated benchmark suites for budget-sensitive prioritization experiments.",
                        "keywords": ["benchmark", "budgeted testing", "evaluation"],
                    },
                ],
            },
            {
                "slug": "bug_report_deduplication",
                "title": "bug report deduplication",
                "summary": "systems that detect whether issue reports refer to the same underlying defect",
                "keywords": ["bug reports", "deduplication", "issue tracking", "similarity"],
                "references": [
                    {
                        "title": "Semantic Retrieval for Duplicate Bug Detection in Issue Trackers",
                        "authors": ["Liam Baker", "Rina Das"],
                        "venue": "Mining Repositories for Software Quality",
                        "year": 2021,
                        "summary": "Applies dense semantic retrieval to match new issue reports with historical duplicates.",
                        "keywords": ["semantic retrieval", "issue trackers", "duplicate detection"],
                    },
                    {
                        "title": "Metadata-Aware Bug Deduplication with Stack Trace Features",
                        "authors": ["Nadia White", "Josef Novak"],
                        "venue": "Automated Debugging Workshop",
                        "year": 2022,
                        "summary": "Combines textual similarity with stack trace and component metadata for deduplication.",
                        "keywords": ["stack traces", "metadata", "bug deduplication"],
                    },
                    {
                        "title": "Cross-Project Transfer for Duplicate Issue Identification",
                        "authors": ["Oscar Meyer", "Leila Rahim"],
                        "venue": "Journal of Empirical Software Analytics",
                        "year": 2023,
                        "summary": "Tests transfer learning strategies for projects with limited duplicate labels.",
                        "keywords": ["cross-project", "transfer learning", "issue identification"],
                    },
                    {
                        "title": "Interactive Duplicate Detection with Reviewer Feedback Loops",
                        "authors": ["Paige Turner", "Haruto Sato"],
                        "venue": "Human-Centered SE Conference",
                        "year": 2024,
                        "summary": "Incorporates triager feedback to iteratively refine duplicate recommendations.",
                        "keywords": ["interactive systems", "triage", "feedback loops"],
                    },
                    {
                        "title": "Synthetic Issue Corpora for Evaluating Bug Deduplication at Scale",
                        "authors": ["Seth Collins", "Aiko Tan"],
                        "venue": "Large-Scale Software Data Workshop",
                        "year": 2024,
                        "summary": "Creates synthetic issue corpora to evaluate duplicate detection under controlled overlap levels.",
                        "keywords": ["synthetic corpora", "scale", "evaluation"],
                    },
                ],
            },
            {
                "slug": "code_summarization",
                "title": "code summarization",
                "summary": "approaches that generate concise natural-language descriptions of source code behavior",
                "keywords": ["code summarization", "documentation", "program understanding", "generation"],
                "references": [
                    {
                        "title": "Structure-Aware Code Summarization with Abstract Syntax Signals",
                        "authors": ["Tristan Bell", "Yuki Morita"],
                        "venue": "Source Code Intelligence Conference",
                        "year": 2020,
                        "summary": "Uses syntax-aware encoders to generate summaries grounded in program structure.",
                        "keywords": ["AST", "summarization", "program structure"],
                    },
                    {
                        "title": "Contrastive Pretraining for Function-Level Documentation Generation",
                        "authors": ["Uma Patel", "Felix Braun"],
                        "venue": "Machine Learning for Code Symposium",
                        "year": 2021,
                        "summary": "Improves documentation generation via contrastive pretraining on code-comment pairs.",
                        "keywords": ["pretraining", "function documentation", "contrastive learning"],
                    },
                    {
                        "title": "Execution Trace Features for More Faithful Code Summaries",
                        "authors": ["Valerie Cross", "Nitin Batra"],
                        "venue": "Program Comprehension Journal",
                        "year": 2023,
                        "summary": "Integrates lightweight execution traces to reduce hallucinated behavior in summaries.",
                        "keywords": ["execution traces", "faithfulness", "summaries"],
                    },
                    {
                        "title": "Human Evaluation Protocols for Developer-Facing Code Summaries",
                        "authors": ["Will Green", "Daria Petrova"],
                        "venue": "Developer Experience Research Forum",
                        "year": 2024,
                        "summary": "Defines human evaluation protocols centered on usefulness and correctness.",
                        "keywords": ["human evaluation", "developer experience", "correctness"],
                    },
                    {
                        "title": "Repository-Level Context for Summarizing Interdependent Functions",
                        "authors": ["Xena Rivera", "Boris Ivanov"],
                        "venue": "Software Intelligence Transactions",
                        "year": 2024,
                        "summary": "Uses repository context to summarize functions whose behavior depends on neighboring modules.",
                        "keywords": ["repository context", "interdependent functions", "summarization"],
                    },
                ],
            },
        ],
    },
]

PROMPT_STYLES = [
    {
        "name": "survey_gap",
        "instruction": "Write a related-work paragraph that surveys prior work on {topic_title}, emphasizing how the literature addresses {focus_area} and where limitations remain for {application}.",
    },
    {
        "name": "compare_methods",
        "instruction": "Draft a related-work section comparing methodological trends in {topic_title}, especially differences between {focus_area} approaches and their suitability for {application}.",
    },
    {
        "name": "evaluation_focus",
        "instruction": "Compose a related-work discussion about {topic_title} with attention to evaluation settings, benchmarks, and the tradeoffs reported for {application}.",
    },
    {
        "name": "robustness_focus",
        "instruction": "Prepare a related-work summary on {topic_title} that highlights robustness, failure modes, and open problems related to {focus_area} in {application}.",
    },
    {
        "name": "benchmark_design",
        "instruction": "Write a related-work prompt for a paper introducing a benchmark on {topic_title}, explaining how earlier studies handled {focus_area} and what is still missing for {application}.",
    },
]

APPLICATIONS = [
    "evidence-grounded scientific writing",
    "decision support in high-stakes settings",
    "resource-constrained deployment",
    "large-scale benchmark construction",
    "human-in-the-loop analysis workflows",
]

FOCUS_AREAS = [
    "data efficiency",
    "generalization across domains",
    "faithfulness and attribution",
    "robustness to noisy inputs",
    "evaluation methodology",
    "scalability constraints",
    "safety and reliability",
    "annotation efficiency",
]


def log(message):
    timestamp = datetime.now().strftime("%H:%M:%S")
    print("[{0}] {1}".format(timestamp, message), flush=True)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def safe_read_json(path):
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def safe_write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")


def safe_write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=True, sort_keys=True))
            handle.write("\n")


def get_seed(config):
    seed = config.get("seed", DEFAULT_SEED)
    if not isinstance(seed, int):
        raise ValueError("Config field 'seed' must be an integer if provided.")
    return seed


def build_domain_index(domains):
    index = {}
    for domain in domains:
        for topic in domain["topics"]:
            index[topic["slug"]] = {
                "domain_name": domain["name"],
                "domain_label": domain["label"],
                "topic": topic,
            }
    return index


def collect_other_references(domains, current_topic_slug):
    others = []
    for domain in domains:
        for topic in domain["topics"]:
            if topic["slug"] == current_topic_slug:
                continue
            for reference in topic["references"]:
                entry = dict(reference)
                entry["_source_topic_slug"] = topic["slug"]
                entry["_source_topic_title"] = topic["title"]
                entry["_source_domain_name"] = domain["name"]
                entry["_source_domain_label"] = domain["label"]
                others.append(entry)
    return others


def make_reference_id(prompt_id, index):
    return "{0}_ref_{1:02d}".format(prompt_id, index)


def build_reference_record(prompt_id, reference_id, reference, relevance_label, rank, source_topic_title, source_domain_name):
    return {
        "reference_id": reference_id,
        "prompt_id": prompt_id,
        "title": reference["title"],
        "authors": reference["authors"],
        "venue": reference["venue"],
        "year": reference["year"],
        "summary": reference["summary"],
        "keywords": reference["keywords"],
        "source_topic": source_topic_title,
        "source_domain": source_domain_name,
        "relevance_label": relevance_label,
        "candidate_rank": rank,
    }


def generate_prompt_text(style_template, domain_label, topic_title, topic_summary, focus_area, application):
    return (
        "Domain: {domain_label}. Topic: {topic_title}. Context: {topic_summary}. "
        + style_template["instruction"].format(
            topic_title=topic_title,
            focus_area=focus_area,
            application=application,
        )
        + " Cite the most relevant prior methods, datasets, and evaluation findings."
    ).format(
        domain_label=domain_label,
        topic_title=topic_title,
        topic_summary=topic_summary,
    )


def generate_benchmark(config):
    seed = get_seed(config)
    rng = random.Random(seed)
    domains = DEFAULT_DOMAINS
    total_prompts = DEFAULT_TOTAL_PROMPTS

    if total_prompts % len(domains) != 0:
        raise ValueError("Total prompts must be divisible by the number of domains.")

    prompts_per_domain = total_prompts // len(domains)
    if prompts_per_domain != 20:
        raise ValueError("Benchmark must contain exactly 20 prompts per domain to satisfy the 60-prompt requirement.")

    prompts = []
    reference_pools = []
    domain_counts = {}
    style_usage = {}
    prompt_counter = 0

    for domain in domains:
        domain_counts[domain["name"]] = 0
        style_usage[domain["name"]] = {}
        topics = domain["topics"]
        if len(topics) != 4:
            raise ValueError("Each domain must define exactly 4 topics for balanced generation.")
        topic_cycle = []
        for topic in topics:
            for style in PROMPT_STYLES:
                topic_cycle.append((topic, style))
        if len(topic_cycle) != prompts_per_domain:
            raise ValueError("Each domain must generate exactly 20 prompt combinations.")
        rng.shuffle(topic_cycle)

        for local_index, (topic, style) in enumerate(topic_cycle, start=1):
            prompt_counter += 1
            prompt_id = "prompt_{0:03d}".format(prompt_counter)
            focus_area = FOCUS_AREAS[(local_index - 1) % len(FOCUS_AREAS)]
            application = APPLICATIONS[(local_index - 1) % len(APPLICATIONS)]

            prompt_record = {
                "prompt_id": prompt_id,
                "domain": domain["name"],
                "domain_label": domain["label"],
                "topic_slug": topic["slug"],
                "topic_title": topic["title"],
                "prompt_style": style["name"],
                "focus_area": focus_area,
                "application_context": application,
                "prompt": generate_prompt_text(
                    style_template=style,
                    domain_label=domain["label"],
                    topic_title=topic["title"],
                    topic_summary=topic["summary"],
                    focus_area=focus_area,
                    application=application,
                ),
                "expected_relevant_reference_count": 5,
                "reference_pool_id": "pool_{0:03d}".format(prompt_counter),
                "created_at_utc": utc_now(),
            }
            prompts.append(prompt_record)

            positive_refs = []
            for ref in topic["references"]:
                positive_refs.append(
                    build_reference_record(
                        prompt_id=prompt_id,
                        reference_id=make_reference_id(prompt_id, len(positive_refs) + 1),
                        reference=ref,
                        relevance_label="relevant",
                        rank=len(positive_refs) + 1,
                        source_topic_title=topic["title"],
                        source_domain_name=domain["name"],
                    )
                )

            distractor_source = collect_other_references(domains, topic["slug"])
            distractors_raw = rng.sample(distractor_source, 3)
            distractor_refs = []
            for item in distractors_raw:
                distractor_refs.append(
                    build_reference_record(
                        prompt_id=prompt_id,
                        reference_id=make_reference_id(prompt_id, len(positive_refs) + len(distractor_refs) + 1),
                        reference=item,
                        relevance_label="distractor",
                        rank=len(positive_refs) + len(distractor_refs) + 1,
                        source_topic_title=item["_source_topic_title"],
                        source_domain_name=item["_source_domain_name"],
                    )
                )

            candidate_references = positive_refs + distractor_refs
            rng.shuffle(candidate_references)
            for rank, candidate in enumerate(candidate_references, start=1):
                candidate["candidate_rank"] = rank

            reference_pools.append(
                {
                    "reference_pool_id": prompt_record["reference_pool_id"],
                    "prompt_id": prompt_id,
                    "domain": domain["name"],
                    "topic_slug": topic["slug"],
                    "topic_title": topic["title"],
                    "candidate_references": candidate_references,
                    "num_candidates": len(candidate_references),
                    "num_relevant": sum(1 for item in candidate_references if item["relevance_label"] == "relevant"),
                    "num_distractors": sum(1 for item in candidate_references if item["relevance_label"] == "distractor"),
                    "created_at_utc": utc_now(),
                }
            )

            domain_counts[domain["name"]] += 1
            style_usage[domain["name"]][style["name"]] = style_usage[domain["name"]].get(style["name"], 0) + 1

    if len(prompts) != DEFAULT_TOTAL_PROMPTS:
        raise ValueError("Generated prompt count does not equal 60.")
    if len(reference_pools) != DEFAULT_TOTAL_PROMPTS:
        raise ValueError("Generated reference pool count does not equal 60.")
    for domain_name, count in domain_counts.items():
        if count != 20:
            raise ValueError("Domain '{0}' has {1} prompts; expected 20.".format(domain_name, count))

    return {
        "seed": seed,
        "prompts": prompts,
        "reference_pools": reference_pools,
        "domain_counts": domain_counts,
        "style_usage": style_usage,
    }


def build_results(success, config_loaded, config_path, prompt_output_path, pool_output_path, benchmark_data=None, error_message=None):
    results = {
        "success": success,
        "config_loaded": config_loaded,
        "config_path": str(config_path),
        "outputs": {
            "prompts": str(prompt_output_path),
            "reference_pools": str(pool_output_path),
            "results": "results.json",
        },
        "created_at_utc": utc_now(),
    }
    if benchmark_data is not None:
        prompts = benchmark_data["prompts"]
        reference_pools = benchmark_data["reference_pools"]
        average_pool_size = 0.0
        if reference_pools:
            average_pool_size = sum(pool["num_candidates"] for pool in reference_pools) / float(len(reference_pools))
        results.update(
            {
                "num_prompts": len(prompts),
                "num_reference_pools": len(reference_pools),
                "domain_distribution": benchmark_data["domain_counts"],
                "style_usage": benchmark_data["style_usage"],
                "average_pool_size": average_pool_size,
                "prompts_per_domain_balanced": all(count == 20 for count in benchmark_data["domain_counts"].values()),
                "exact_prompt_target_met": len(prompts) == 60,
            }
        )
    if error_message:
        results["error"] = error_message
    return results


def main():
    config_path = Path("configs") / "experiment_config.json"
    prompt_output_path = Path("data") / "benchmark" / "prompts.jsonl"
    pool_output_path = Path("data") / "benchmark" / "reference_pools.jsonl"
    results_path = Path("results.json")

    config_loaded = False
    try:
        log("Starting synthetic citation benchmark generation")
        config = safe_read_json(config_path)
        config_loaded = config_path.exists()
        if config_loaded:
            log("Loaded configuration from {0}".format(config_path))
        else:
            log("Configuration file not found at {0}; using defaults".format(config_path))

        benchmark_data = generate_benchmark(config)

        log("Writing prompts to {0}".format(prompt_output_path))
        safe_write_jsonl(prompt_output_path, benchmark_data["prompts"])

        log("Writing reference pools to {0}".format(pool_output_path))
        safe_write_jsonl(pool_output_path, benchmark_data["reference_pools"])

        results = build_results(
            success=True,
            config_loaded=config_loaded,
            config_path=config_path,
            prompt_output_path=prompt_output_path,
            pool_output_path=pool_output_path,
            benchmark_data=benchmark_data,
        )
        safe_write_json(results_path, results)

        log("Benchmark generation complete")
        log("Generated {0} prompts across {1} domains".format(results["num_prompts"], len(results["domain_distribution"])))
        return 0
    except Exception as exc:
        error_message = "{0}: {1}".format(type(exc).__name__, str(exc))
        details = traceback.format_exc()
        log("ERROR: {0}".format(error_message))

        failure_results = build_results(
            success=False,
            config_loaded=config_loaded,
            config_path=config_path,
            prompt_output_path=prompt_output_path,
            pool_output_path=pool_output_path,
            benchmark_data=None,
            error_message=error_message,
        )
        failure_results["traceback"] = details
        try:
            safe_write_json(results_path, failure_results)
            log("Wrote failure details to {0}".format(results_path))
        except Exception as write_exc:
            log("Failed to write results.json: {0}: {1}".format(type(write_exc).__name__, str(write_exc)))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())