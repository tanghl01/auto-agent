"""Compatibility exports for top-venue manuscript review tooling."""

from ara.tools.external_feedback import (
    EXTERNAL_FEEDBACK_SCHEMA_VERSION,
    ExternalFeedbackIngestor,
    ExternalFeedbackSource,
    normalize_external_feedback,
)
from ara.tools.topvenue_review import (
    REVISION_STRATEGY_SCHEMA_VERSION,
    SUBMISSION_CHECKLIST_SCHEMA_VERSION,
    SUBMISSION_PACKAGE_SCHEMA_VERSION,
    TOPVENUE_REVIEW_SCHEMA_VERSION,
    RequiredFormsSupport,
    RevisionStrategyBuilder,
    SubmissionArtifactInput,
    SubmissionChecklistGenerator,
    SubmissionPackageBuilder,
    TopVenueReviewSimulator,
    simulate_topvenue_review,
)

__all__ = [
    "EXTERNAL_FEEDBACK_SCHEMA_VERSION",
    "REVISION_STRATEGY_SCHEMA_VERSION",
    "SUBMISSION_CHECKLIST_SCHEMA_VERSION",
    "SUBMISSION_PACKAGE_SCHEMA_VERSION",
    "TOPVENUE_REVIEW_SCHEMA_VERSION",
    "ExternalFeedbackIngestor",
    "ExternalFeedbackSource",
    "RequiredFormsSupport",
    "RevisionStrategyBuilder",
    "SubmissionArtifactInput",
    "SubmissionChecklistGenerator",
    "SubmissionPackageBuilder",
    "TopVenueReviewSimulator",
    "normalize_external_feedback",
    "simulate_topvenue_review",
]
