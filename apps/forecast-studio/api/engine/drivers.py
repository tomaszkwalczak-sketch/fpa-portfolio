"""The editable state of a forecast: drivers and adjustments (FORECAST_STUDIO.md section 4.1 and 4.5).

These models are the single definition used by the engine, by the API (request validation) and by the JSON stored in
plan.DriverSet. Month indexes are 0..11 inside the 12-month window; month 0 is the month after the as-of month.
Validation is strict on purpose (lengths, ranges, list sizes): the endpoint is public.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

N = 12  # months in the forecast window
Month = Field(ge=0, le=N - 1)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _twelve(values: list[float], name: str) -> list[float]:
    if len(values) != N:
        raise ValueError(f"{name} needs exactly {N} values")
    return values


class Pipe(_Model):
    created: list[float]  # qualified pipeline created per month, EUR
    win: float = Field(ge=0, le=100)  # win rate, %
    cycle: int = Field(ge=0, le=24)  # sales cycle, months

    @field_validator("created")
    @classmethod
    def _len(cls, v: list[float]) -> list[float]:
        return _twelve(v, "pipe.created")


class RegionDrivers(_Model):
    method: Literal["runrate", "monthly", "pipeline"] = "runrate"
    nb: float = Field(ge=0, le=1e9)  # new-business ARR per average month, EUR
    monthly: list[float]
    pipe: Pipe
    expA: float = Field(ge=0, le=200)  # % a year
    contrA: float = Field(ge=0, le=200)
    churnA: float = Field(ge=0, le=200)
    note: str = Field(default="", max_length=300)

    @field_validator("monthly")
    @classmethod
    def _len(cls, v: list[float]) -> list[float]:
        return _twelve(v, "monthly")


class Deal(_Model):
    name: str = Field(max_length=80)
    region: int = Field(ge=0, le=20)
    product: int = Field(ge=0, le=20)
    arr: float = Field(ge=0, le=1e9)
    month: int = Month
    prob: float = Field(ge=0, le=100)


class DeptDrivers(_Model):
    hires: list[float]
    attrA: float = Field(ge=0, le=100)
    cph: float = Field(ge=0, le=1e6)  # loaded monthly cost per head, EUR

    @field_validator("hires")
    @classmethod
    def _hires(cls, v: list[float]) -> list[float]:
        _twelve(v, "hires")
        if any(h < 0 or h > 200 for h in v):
            raise ValueError("hires must be between 0 and 200 a month")
        return v


class People(_Model):
    depts: list[DeptDrivers]
    merit: float = Field(ge=0, le=100)  # % from January
    commission: float = Field(ge=0, le=100)  # % of new and expansion ARR


class CostAccount(_Model):
    method: Literal["pctRev", "perHead", "fixed"]
    val: float = Field(ge=0, le=1e9)
    seas: list[float]
    py: list[float]  # the prior-year pattern, kept for "Reset to last year"

    @field_validator("seas", "py")
    @classmethod
    def _seas(cls, v: list[float]) -> list[float]:
        _twelve(v, "seasonality")
        if any(x < 0 or x > 20 for x in v):
            raise ValueError("seasonality values must be between 0 and 20")
        return v


class CostOneOff(_Model):
    acc: str = Field(max_length=8)
    month: int = Month
    amt: float = Field(ge=-1e9, le=1e9)
    desc: str = Field(default="", max_length=120)


class Costs(_Model):
    acc: dict[str, CostAccount]
    oneoffs: list[CostOneOff] = Field(default_factory=list, max_length=50)


class CapexOneOff(_Model):
    month: int = Month
    amt: float = Field(ge=0, le=1e9)
    desc: str = Field(default="", max_length=120)


class Capex(_Model):
    pct: float = Field(ge=0, le=100)  # maintenance capex, % of revenue
    perHire: float = Field(ge=0, le=1e6)
    oneoffs: list[CapexOneOff] = Field(default_factory=list, max_length=50)


class Fx(_Model):
    start: float = Field(ge=0.5, le=2.0)  # EUR/USD in month 0
    end: float = Field(ge=0.5, le=2.0)  # EUR/USD in month 11
    naUsd: float = Field(ge=0, le=100)  # % of North America revenue billed in USD
    hostUsd: float = Field(ge=0, le=100)  # % of hosting paid in USD


class Drivers(_Model):
    regions: list[RegionDrivers]
    deals: list[Deal] = Field(default_factory=list, max_length=50)
    seasNB: list[float]
    prodMix: list[float]
    uplift: float = Field(ge=0, le=100)  # price increase at January renewals, %
    usagePct: float = Field(ge=0, le=500)
    psRate: float = Field(ge=0, le=1e6)  # services billing per consultant per month, EUR
    seasUtil: list[float]
    people: People
    costs: Costs
    capex: Capex
    fx: Fx

    @field_validator("seasNB", "seasUtil")
    @classmethod
    def _seas(cls, v: list[float]) -> list[float]:
        _twelve(v, "seasonality")
        if any(x < 0 or x > 20 for x in v):
            raise ValueError("seasonality values must be between 0 and 20")
        return v

    @field_validator("prodMix")
    @classmethod
    def _mix(cls, v: list[float]) -> list[float]:
        if not v or len(v) > 10 or any(x < 0 or x > 1000 for x in v):
            raise ValueError("prodMix needs one non-negative share per product")
        return v


class Adjustment(_Model):
    """One management adjustment (section 4.5). Applied to every scenario, after the drivers."""

    id: int = Field(ge=0, le=10**9)
    acc: str = Field(max_length=8)
    months: list[int] = Field(min_length=1, max_length=N)
    type: Literal["increase", "decrease", "replace", "shift"]
    unit: Literal["eur", "pct"] = "eur"
    amount: float = Field(ge=0, le=1e10)
    spread: Literal["perMonth", "total"] = "perMonth"
    target: int = Field(default=0, ge=0, le=N - 1)
    where: str = Field(default="All", max_length=40)
    comment: str = Field(min_length=1, max_length=300)
    source: Literal["Manual", "AI"] = "Manual"
    on: bool = True

    @field_validator("months")
    @classmethod
    def _months(cls, v: list[int]) -> list[int]:
        if any(m < 0 or m >= N for m in v) or len(set(v)) != len(v):
            raise ValueError("months must be distinct values between 0 and 11")
        return v

    @field_validator("comment")
    @classmethod
    def _comment(cls, v: str) -> str:
        if not v.strip():  # the database refuses a blank comment too
            raise ValueError("a comment is required")
        return v.strip()

    def touched(self) -> set[int]:
        """The months whose value this adjustment changes: its months, and for a shift also the target."""
        return set(self.months) | ({self.target} if self.type == "shift" else set())

    @model_validator(mode="after")
    def _rules(self) -> Adjustment:
        if self.type != "replace" and self.amount <= 0:
            raise ValueError("the amount must be above zero")
        if self.type == "shift" and self.target in self.months:
            raise ValueError("the shift target must not be one of the source months")
        return self
