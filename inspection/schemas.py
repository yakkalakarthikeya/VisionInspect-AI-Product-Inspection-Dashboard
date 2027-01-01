"""Validated model contracts and application records."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Severity = Literal["minor", "moderate", "severe", "unknown"]
Verdict = Literal["supported", "uncertain", "unsupported"]
Grade = Literal["Excellent", "Good", "Fair", "Poor", "Insufficient Evidence"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Box(Contract):
    # Qwen-style normalized coordinates, x1/y1/x2/y2, inclusive 0–1000.
    x1: int = Field(ge=0, le=1000)
    y1: int = Field(ge=0, le=1000)
    x2: int = Field(ge=0, le=1000)
    y2: int = Field(ge=0, le=1000)

    @model_validator(mode="after")
    def ordered(self):
        if self.x1 >= self.x2 or self.y1 >= self.y2:
            raise ValueError("Box must have positive area")
        return self


class ProductCandidate(Contract):
    id: str
    label: str
    similarity: float


class ProductDetails(Contract):
    brand: str | None = Field(default=None, max_length=120)
    manufacturer: str | None = Field(default=None, max_length=120)
    model_name: str | None = Field(default=None, max_length=120)
    made_in: str | None = Field(default=None, max_length=120)
    manufactured_on: str | None = Field(default=None, max_length=80)
    batch: str | None = Field(default=None, max_length=100)
    specifications: str | None = Field(default=None, max_length=320)


class Recognition(ProductDetails):
    product_name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    visible_components: list[str] = Field(max_length=30)
    uncertainty: str = Field(min_length=1, max_length=1000)
    candidates: list[ProductCandidate] = Field(default_factory=list, max_length=5)
    needs_confirmation: bool = False
    user_confirmed: bool = False
    method: str = ""
    product_id: str | None = None
    sources: dict[str, Literal["Product photo", "Label photo", "User entry"]] = Field(default_factory=dict)
    label_status: Literal["not_scanned", "unavailable", "read", "unreadable"] = "not_scanned"
    product_overview: str = Field(default="", max_length=1000)


class Defect(Contract):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=700)
    location: str = Field(min_length=1, max_length=200)
    severity: Severity
    evidence: str = Field(min_length=1, max_length=700)
    observation: Literal["observed", "possible"]
    uncertainty: str = Field(min_length=1, max_length=700)
    box: Box | None = None


class Analysis(Contract):
    complete: bool
    defects: list[Defect] = Field(max_length=20)
    notes: list[str] = Field(max_length=20)


class ReviewItem(Contract):
    index: int = Field(ge=0)
    verdict: Verdict
    rationale: str = Field(min_length=1, max_length=700)


class Review(Contract):
    items: list[ReviewItem] = Field(max_length=20)


class ValidatedFinding(Contract):
    defect: Defect
    verdict: Verdict
    review_note: str
    confidence: Literal["limited", "moderate"]


class Quality(Contract):
    width: int
    height: int
    sharpness: float
    status: Literal["usable", "warning", "unsuitable"]
    notes: list[str]


class Assessment(Contract):
    grade: Grade
    explanation: str
    limitations: list[str]


class Visualization(Contract):
    kind: Literal["anomaly"]
    image_data_url: str
    caption: str


class InspectionResult(Contract):
    recognition: Recognition
    analysis: Analysis
    findings: list[ValidatedFinding]
    quality: Quality
    criteria: list[str]
    assessment: Assessment
    model_config_used: dict
    elapsed_seconds: float
    visualizations: list[Visualization] = Field(default_factory=list)
    screening: Literal["not_run", "flagged", "no_signal", "limited", "unavailable"] = "not_run"
    next_step: str = ""
    # Pixel rectangles (x, y, width, height) in the stored contact sheet.
    view_rects: list[tuple[int, int, int, int]] = Field(default_factory=list, max_length=4)
