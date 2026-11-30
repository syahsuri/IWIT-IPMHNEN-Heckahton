"""Controlled vocabularies shared by models, APIs and reports."""

from enum import StrEnum


class EvidenceQuality(StrEnum):
    WEAK = "Weak"
    MODERATE = "Moderate"
    STRONG = "Strong"


class InternalStatus(StrEnum):
    """The team's own review state. Never an official verdict."""

    NEW = "New"
    INVESTIGATING = "Investigating"
    NEEDS_EVIDENCE = "Needs Evidence"
    APPROVED = "Approved"
    READY_TO_SUBMIT = "Ready to Submit"
    DISCARDED = "Discarded"


class Priority(StrEnum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


class OfficialStatus(StrEnum):
    """Status assigned by the competition organizers (recorded manually)."""

    PENDING = "Pending"
    VALID = "Valid"
    REJECTED = "Rejected"
    DUPLICATE = "Duplicate"


class SubmissionStatus(StrEnum):
    """Candidate-level mirror of the official status, plus 'not yet submitted'."""

    NOT_SUBMITTED = "Not Submitted"
    PENDING = "Pending"
    VALID = "Valid"
    REJECTED = "Rejected"
    DUPLICATE = "Duplicate"


class SourceType(StrEnum):
    SEARCH_ENGINE = "Search Engine"
    GOVERNMENT_ADVISORY = "Government Advisory"
    OFFICIAL_REPORT = "Official Report"
    NEWS = "News Publication"
    SECURITY_RESEARCH = "Security Research Directory"
    OTHER = "Other"
