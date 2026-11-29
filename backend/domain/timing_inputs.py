from datetime import date
from typing import Annotated

from pydantic import Field, model_validator

from domain.show_inputs import ChangeoverFeatures, Code, Label, VenueClass


class MeasuredChangeover(ChangeoverFeatures):
    sample_code: Code
    rehearsal_ref: Label
    venue_class: VenueClass
    measured_on: date
    elapsed_seconds: Annotated[int, Field(ge=5, le=900)]

    @model_validator(mode="after")
    def elapsed_includes_hold(self):
        if self.elapsed_seconds <= self.hold_seconds:
            raise ValueError("elapsed time must include both the technical hold and the crew movement")
        return self
