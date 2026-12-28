"""Explicit product profiles prevent applying a defect model to the wrong product."""
import json
import re
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Literal

class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    label: str = Field(min_length=1, max_length=100)
    match_terms: list[str] = Field(min_length=1)
    yolo_weights: str | None = None
    yolo_confidence: float = Field(default=0.5, gt=0, le=1)
    severity_by_label: dict[str, Literal["minor", "moderate", "severe", "unknown"]] = Field(default_factory=dict)
    patchcore_checkpoint: str | None = None
    anomaly_threshold: float | None = Field(default=None, gt=0)

    @field_validator("match_terms")
    @classmethod
    def nonempty_terms(cls, values):
        if any(not x.strip() for x in values):
            raise ValueError("match_terms cannot contain empty strings")
        return [x.strip().lower() for x in values]

    def matches(self, recognition):
        text = (recognition.product_name + " " + recognition.category).lower().replace("adaptor", "adapter")
        terms = [term.replace("adaptor", "adapter") for term in self.match_terms]
        return any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text) for term in terms)


def load_profiles(data_dir: Path):
    path = Path(data_dir) / "inspection_profiles.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    profiles = [Profile.model_validate(item) for item in raw]
    if len({p.id for p in profiles}) != len(profiles):
        raise ValueError("Inspection profile IDs must be unique")
    return {p.id: p for p in profiles}


def resolve_weight(data_dir, value):
    path = Path(value)
    return path if path.is_absolute() else Path(data_dir) / path
