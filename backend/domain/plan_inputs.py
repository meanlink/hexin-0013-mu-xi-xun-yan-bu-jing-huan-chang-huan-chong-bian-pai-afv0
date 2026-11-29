from enum import StrEnum
from typing import Annotated

from pydantic import Field, StringConstraints

from domain.show_inputs import Input


class BufferState(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    SUPERSEDED = "superseded"


class BuildPlan(Input):
    revision: Annotated[int, Field(ge=1)]


class SetAllocation(Input):
    allocated_seconds: Annotated[int, Field(ge=1, le=900)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=240)]
