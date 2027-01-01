"""One validated representation for the API, Firestore, tasks and evaluation."""

from typing import ClassVar, Self
from pydantic import BaseModel, ConfigDict, Field, model_validator

PREFIX = "PATH_GROUP_V1:"
INSTRUCTIONS = """Input is a group of PATH updates. latest is authoritative. history is newest first, context only. Use only clearly related background. Never revive obsolete status, estimates, alternatives or cross-honoring. Preserve resuming versus restored. Tag only current impacts in latest. Do not tag the site of an incident alone. Times are publication timestamps, not event times."""


class Update(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", strict=True, str_strip_whitespace=True
    )
    time: int = Field(ge=0, le=253402300799999)
    text: str = Field(min_length=1, max_length=3000)


class Group(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")
    latest: Update
    history: list[Update] = Field(max_length=3)

    @model_validator(mode="after")
    def chronological(self) -> Self:
        last = self.latest
        for item in self.history:
            if not 0 < last.time - item.time <= 90 * 60 * 1000:
                raise ValueError("Expected recent, strictly older updates")
            last = item
        return self

    def encode(self) -> str:
        return PREFIX + self.model_dump_json()


def decode(text: str) -> Group | None:
    return (
        Group.model_validate_json(text[len(PREFIX) :])
        if text.startswith(PREFIX)
        else None
    )
