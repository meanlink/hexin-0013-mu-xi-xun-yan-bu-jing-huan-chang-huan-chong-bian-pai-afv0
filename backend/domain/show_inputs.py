from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


Code = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9-]{2,23}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class VenueClass(StrEnum):
    BLACKBOX = "blackbox"
    PROSCENIUM = "proscenium"
    COMMUNITY = "community"


class PerformanceState(StrEnum):
    PLANNING = "planning"
    LOCKED = "locked"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Setup(Input):
    venue: Label
    venue_class: VenueClass
    changeover_budget_seconds: Annotated[int, Field(ge=30, le=3600)]


class NewPerformance(Setup):
    code: Code
    title: Label


class ChangeoverFeatures(Input):
    panels: Annotated[int, Field(ge=1, le=18)]
    crew: Annotated[int, Field(ge=2, le=12)]
    crossing_m: Annotated[int, Field(ge=1, le=40)]
    hold_seconds: Annotated[int, Field(ge=0, le=90)]


class CueSetup(ChangeoverFeatures):
    scene: Label
    slot_limit_seconds: Annotated[int, Field(ge=10, le=900)]

    @model_validator(mode="after")
    def require_room_for_changeover(self):
        if self.slot_limit_seconds <= self.hold_seconds:
            raise ValueError("cue slot must exceed the technical hold")
        return self


class NewCue(CueSetup):
    cue_code: Code


class ReorderCues(Input):
    cue_codes: Annotated[list[Code], Field(min_length=2, max_length=60)]
