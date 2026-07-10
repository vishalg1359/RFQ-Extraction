from __future__ import annotations

from typing import Literal, Optional, Union
from pydantic import BaseModel, Field, ConfigDict, field_validator

Priority = Literal["low", "medium", "high", "urgent"]

# Real model confidence is 0..1. The value -1 is a reserved sentinel used by
# no-key stub mode to signal "no real extraction happened" (see README).
STUB_CONFIDENCE = -1.0
_CONFIDENCE_FIELD = Field(ge=STUB_CONFIDENCE, le=1.0)


class Customer(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None


class RequestInfo(BaseModel):
    dueDate: Optional[str] = Field(default=None, description="YYYY-MM-DD or null")
    priority: Priority = "medium"
    specialInstructions: Optional[str] = None

    @field_validator("dueDate")
    @classmethod
    def empty_due_date_to_none(cls, value: Optional[str]) -> Optional[str]:
        if value in ("", "null", "None"):
            return None
        return value


class LineItem(BaseModel):
    partNumber: str
    manufacturer: Optional[str] = None
    description: Optional[str] = None
    quantity: int = Field(default=0, ge=0)
    targetPrice: Optional[float] = None
    notes: Optional[str] = None

    @field_validator("partNumber")
    @classmethod
    def part_number_required(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("partNumber is required for RFQ line items")
        return value


class RfqResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isRfq: Literal[True]
    confidence: float = _CONFIDENCE_FIELD
    customer: Customer
    request: RequestInfo
    lineItems: list[LineItem]
    warnings: list[str] = Field(default_factory=list)


class NonRfqResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isRfq: Literal[False]
    confidence: float = _CONFIDENCE_FIELD
    reason: str


IngestResult = Union[RfqResult, NonRfqResult]
