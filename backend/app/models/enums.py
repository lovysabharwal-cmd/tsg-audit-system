from enum import StrEnum


class AuditStatus(StrEnum):
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    RETURNED = "returned"
    CANCELLED = "cancelled"


AUDITOR_EDITABLE = {AuditStatus.IN_PROGRESS, AuditStatus.RETURNED}


class TemplateStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class QuestionType(StrEnum):
    MULTIPLE_CHOICE = "multiple_choice"   # one or many options (options[].score)
    YES_NO = "yes_no"
    RATING = "rating"                     # config: min, max
    NUMERIC = "numeric"                   # config: min, max, target ranges
    TEXT = "text"
    DROPDOWN = "dropdown"
    DATETIME = "datetime"
    PHOTO = "photo"                       # the answer is the photo evidence itself
    VOICE = "voice"                       # the answer is a voice recording
    MULTI_PHOTO = "multi_photo"
    OBSERVATION = "observation"           # free section-level observation


class MediaKind(StrEnum):
    PHOTO = "photo"
    AUDIO = "audio"


class FindingSource(StrEnum):
    PHOTO_AI = "photo_ai"
    VOICE_AI = "voice_ai"
    SUMMARY_AI = "summary_ai"
    REVIEWER = "reviewer"


class FindingStatus(StrEnum):
    SUGGESTED = "suggested"   # AI output, not yet reviewed
    ACCEPTED = "accepted"
    EDITED = "edited"
    DISMISSED = "dismissed"
