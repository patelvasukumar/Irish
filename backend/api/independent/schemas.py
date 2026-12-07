"""Request / response models for the Irish API (no imports from other app files)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, HttpUrl

StatusLiteral = Literal["Applied", "Interview in progress", "Rejected", "Successful"]


# ---- Resumes / postings -----------------------------------------------
class ResumeText(BaseModel):
    name: str = Field("Pasted resume", max_length=200)
    text: str = Field(..., min_length=30, max_length=60_000)


class PostingLink(BaseModel):
    url: HttpUrl


class PostingText(BaseModel):
    text: str = Field(..., min_length=30, max_length=60_000)
    url: str | None = None


class MatchRequest(BaseModel):
    resume_id: str | None = Field(None, description="Leave empty to use the profile form")
    posting_id: str


class TailorRequest(MatchRequest):
    instructions: str = Field("", max_length=2000)
    provider: Literal["ollama", "groq", "gemini", "claude", "stub"] | None = None


class CoverLetterRequest(MatchRequest):
    # Write from the tailored resume when there is one, so letter and resume agree.
    tailored_id: str | None = None
    tone: Literal["professional", "enthusiastic", "concise"] = "professional"
    instructions: str = Field("", max_length=2000)
    provider: Literal["ollama", "groq", "gemini", "claude", "stub"] | None = None


class FollowUpRequest(BaseModel):
    instructions: str = Field("", max_length=2000)
    provider: Literal["ollama", "groq", "gemini", "claude", "stub"] | None = None


class FollowUpEdit(BaseModel):
    subject: str = Field(..., min_length=3, max_length=300)
    body: str = Field(..., min_length=10, max_length=20_000)


class FollowUpMute(BaseModel):
    muted: bool


class TailoredEdit(BaseModel):
    text: str = Field(..., min_length=10, max_length=60_000)


class SaveRequest(BaseModel):
    format: Literal["docx", "pdf", "txt"] = "pdf"
    file_name: str | None = Field(None, max_length=120)
    company: str | None = Field(None, max_length=120)


class ApplyRequest(BaseModel):
    tailored_id: str
    credential_id: str | None = None


class ResumeFromTailored(BaseModel):
    tailored_id: str


# ---- Applications in progress (Tailor tab) --------------------------------
ResumeSource = Literal["upload", "submitted", "profile"]


class ApplicationChanges(BaseModel):
    """Only the fields that are sent are changed; send null to clear one."""
    resume_id: str | None = None
    resume_source: ResumeSource | None = None
    posting_id: str | None = None
    tailored_id: str | None = None
    match_score: int | None = Field(None, ge=0, le=100)
    credential_id: str | None = None
    cover_letter_id: str | None = None


class OpenPortalRequest(BaseModel):
    credential_id: str | None = None


# ---- Apply agent (C9) -------------------------------------------------------
class StartApplyAgent(BaseModel):
    credential_id: str | None = None


class AgentAnswer(BaseModel):
    field_id: str = Field(..., max_length=100)
    value: str = Field("", max_length=5000)
    save: bool = False


class AgentAnswers(BaseModel):
    answers: list[AgentAnswer] = Field(default_factory=list, max_length=200)


class AgentEdit(BaseModel):
    field_id: str = Field(..., max_length=100)
    value: str = Field("", max_length=5000)


class AgentReview(BaseModel):
    action: Literal["continue", "stop"] = "continue"
    edits: list[AgentEdit] = Field(default_factory=list, max_length=200)


class AgentSubmit(BaseModel):
    approve: bool


class SavedAnswerUpdate(BaseModel):
    answer: str = Field(..., min_length=1, max_length=5000)


# ---- Tracker --------------------------------------------------------------
class JobCreate(BaseModel):
    title: str = Field(..., max_length=200)
    company: str = Field(..., max_length=200)
    city: str | None = None
    province: str | None = None
    url: str | None = None
    status: StatusLiteral = "Applied"
    notes: str = ""
    resume_id: str | None = None


class JobUpdate(BaseModel):
    title: str | None = None
    company: str | None = None
    city: str | None = None
    province: str | None = None
    url: str | None = None
    status: StatusLiteral | None = None
    notes: str | None = None


class EmailIn(BaseModel):
    subject: str = Field(..., max_length=500)
    sender: str = Field(..., max_length=300)
    snippet: str = Field("", max_length=2000)
    received_at: str | None = None
    link: str | None = None


class SuccessAction(BaseModel):
    action: Literal["delete_history", "save_zip", "stop_tracker"]
    confirm: bool = False


class TrackerToggle(BaseModel):
    enabled: bool


class RelinkEmail(BaseModel):
    job_id: str


# ---- Credentials ---------------------------------------------------------
class CredentialCreate(BaseModel):
    company: str = Field(..., min_length=1, max_length=200)
    site_url: HttpUrl
    username: str = Field(..., min_length=1, max_length=300)
    password: str = Field(..., min_length=1, max_length=500)
    permission_to_apply: bool = False


class CredentialUpdate(BaseModel):
    company: str | None = None
    site_url: HttpUrl | None = None
    username: str | None = None
    password: str | None = None
    permission_to_apply: bool | None = None


# ---- Profile ------------------------------------------------------------
class Experience(BaseModel):
    title: str = ""
    company: str = ""
    location: str | None = None
    start: str = ""
    end: str | None = None
    bullets: list[str] = []


class Education(BaseModel):
    credential: str = ""
    institution: str = ""
    start: str = ""
    end: str | None = None


class Project(BaseModel):
    name: str = ""
    description: str = ""
    technologies: list[str] = []


class Profile(BaseModel):
    full_name: str = Field("", max_length=200)
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    province: str | None = None
    linkedin: str | None = None
    github: str | None = None
    # Used by the apply agent for address fields on job sites.
    address: str | None = None
    postal_code: str | None = None
    country: str | None = "Canada"
    summary: str = ""
    skills: list[str] = []
    experience: list[Experience] = []
    education: list[Education] = []
    projects: list[Project] = []
    certifications: list[str] = []
