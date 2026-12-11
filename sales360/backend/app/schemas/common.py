from datetime import datetime
from decimal import Decimal
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator

T = TypeVar("T")

# Money is serialized as a string ("1234.50") to avoid float rounding in JSON clients.
MoneyOut = Annotated[Decimal, PlainSerializer(lambda v: f"{v:.2f}", return_type=str)]
MoneyIn = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class UserBrief(ORM):
    id: int
    full_name: str
    email: str


class AccountBrief(ORM):
    id: int
    code: str
    name: str


class Message(BaseModel):
    message: str


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)


def strip_or_none(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


class Clean(BaseModel):
    """Base for inputs: trims strings and turns empty strings into None."""
    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def _empty_to_none(cls, v):
        return strip_or_none(v)


class HistoryEntry(BaseModel):
    id: int
    action: str
    summary: str
    created_at: datetime
    user: str
    changes: dict | None = None
