"""Literature scouting and novelty gate scaffolding."""

from ara.literature.memory import (
    LiteratureMemory,
    LiteratureMemoryRecord,
    default_literature_memory_path,
    load_literature_memory,
    write_literature_memory,
)
from ara.literature.novelty import NoveltyAssessment, assess_idea_text, write_novelty_assessment
from ara.literature.prior_art import PaperMetadata, PriorArtEntry, load_paper_metadata
from ara.literature.scout import (
    LiteratureScoutingResult,
    LiteratureSeed,
    build_literature_report,
    build_literature_seed,
    render_literature_artifacts,
    write_literature_artifacts,
)

__all__ = [
    "LiteratureScoutingResult",
    "LiteratureSeed",
    "LiteratureMemory",
    "LiteratureMemoryRecord",
    "NoveltyAssessment",
    "PaperMetadata",
    "PriorArtEntry",
    "assess_idea_text",
    "build_literature_report",
    "build_literature_seed",
    "default_literature_memory_path",
    "load_paper_metadata",
    "load_literature_memory",
    "render_literature_artifacts",
    "write_literature_artifacts",
    "write_literature_memory",
    "write_novelty_assessment",
]
