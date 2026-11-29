from datetime import date
from typing import Annotated

from pydantic import Field, StringConstraints

from domain.show_inputs import Code, Input, Label, VenueClass


class OpenTrialSession(Input):
    venue: Label
    venue_class: VenueClass
    trial_date: date
    slot_quota: Annotated[int, Field(ge=1, le=100)]
    show_codes: Annotated[list[Code], Field(min_length=1, max_length=20)]


class SubmitTrialBooking(Input):
    show_code: Code


class CancelTrialBooking(Input):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=240)]


class CompleteTrialPractice(Input):
    sample_code: Code
    rehearsal_ref: Label
    measured_on: date
    elapsed_seconds: Annotated[int, Field(ge=5, le=900)]
