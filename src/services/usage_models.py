from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class BillingPeriod(BaseModel):
    type: Literal["calendar_month", "provider_billing_cycle", "daily"]
    label: str
    start: datetime | date | None
    end: datetime | date | None


class UsageData(BaseModel):
    provider: str
    scope: str
    current_usage: float
    limit: float | None
    unit: str
    billing_period: BillingPeriod
    retrieved_at: datetime


class UsageError(BaseModel):
    provider: str
    field: str | None = None
    code: str
    message: str


class UsageResponse(BaseModel):
    usage: list[UsageData]
    errors: list[UsageError] = Field(default_factory=list)
