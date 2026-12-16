"""Request and response shapes."""
from __future__ import annotations
from datetime import date, datetime
from typing import Literal
from typing import Annotated
from pydantic import field_validator, BaseModel, ConfigDict, Field, StringConstraints

Role = Literal["reporter", "triager", "admin"]
# a plain address check: internal domains such as college.local must be allowed
EmailStr = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=255,
                                            pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str
    role: Role
    is_active: bool
    created_at: datetime


class UserCreate(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    password: str
    role: Role = "reporter"


class UserUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = None


class ProjectIn(BaseModel):
    key: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=200)
    tracker: Literal["manual", "bugzilla", "github"] = "manual"
    source_config: dict = {}


class ProjectUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    tracker: Literal["manual", "bugzilla", "github"] | None = None
    source_config: dict | None = None

    @field_validator("source_config")
    @classmethod
    def _server_https(cls, v):
        if v and v.get("server") and not str(v["server"]).startswith("https://"):
            raise ValueError("server must be an https:// address")
        return v


class PasswordChange(BaseModel):
    current: str = Field(min_length=1, max_length=200)
    new: str = Field(min_length=8, max_length=200)


class ProjectOut(ProjectIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime
    n_reports: int = 0


class ReportIn(BaseModel):
    project_id: int
    title: str = Field(min_length=3, max_length=500)
    description: str = Field("", max_length=20000)
    component: str = Field("", max_length=200)
    reporter_severity: str = Field("", max_length=40)


class PredictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    level: int
    severity: str
    confidence: str
    reliability: float
    second_look: bool
    scores: list
    explanation: dict
    model_version_id: int | None
    created_at: datetime


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    triager_id: int
    level: int
    agreed_with_model: bool
    comment: str
    created_at: datetime


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    external_id: str | None
    title: str
    description: str
    component: str
    reporter_severity: str
    source: str
    status: str
    created_by: int | None
    filed_at: datetime
    created_at: datetime
    prediction: PredictionOut | None = None
    decision: dict | None = None


class ReportDetail(ReportOut):
    predictions: list[PredictionOut] = []
    decisions: list[DecisionOut] = []


class ReportPage(BaseModel):
    total: int
    items: list[ReportOut]


class BugzillaImportIn(BaseModel):
    project_id: int
    product: str = Field(min_length=1, max_length=120)
    component: str | None = None
    since: date
    until: date | None = None
    limit: int = Field(200, ge=1, le=5000)
    defects_only: bool = True


class GithubImportIn(BaseModel):
    project_id: int
    repo: str = Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    since: date | None = None
    state: Literal["open", "closed", "all"] = "all"
    limit: int = Field(200, ge=1, le=5000)
    token: str | None = Field(None, description="optional; used for this request only and never stored")


class ImportJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    kind: str
    params: dict
    status: str
    n_imported: int
    n_skipped: int
    error: str
    created_by: int
    started_at: datetime
    finished_at: datetime | None


class PredictIn(BaseModel):
    title: str = Field(min_length=3, max_length=500)
    description: str = Field("", max_length=20000)
    component: str | None = None
    reporter_severity: str | None = None


TokenOut.model_rebuild()
