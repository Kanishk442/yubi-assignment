from datetime import date
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, Field, field_validator
import numpy as np

from .conventions import DayCountConvention, BusinessDayConvention, Frequency


class CashFlow(BaseModel):
    accrual_start: date
    accrual_end: date
    payment_date: date
    coupon_amount: float
    principal_amount: float
    total_amount: float
    year_fraction: float
    time_from_settlement: float
    discount_factor: float = 1.0
    present_value: float = 0.0


class BondSpec(BaseModel):
    isin: str = Field(..., min_length=1)
    face_value: float = Field(default=100.0, gt=0)
    coupon_rate: float = Field(..., ge=0.0, le=1.0)
    issue_date: date
    maturity_date: date
    frequency: Frequency = Frequency.SEMI_ANNUAL
    day_count: DayCountConvention = DayCountConvention.THIRTY_360_US
    business_day_convention: BusinessDayConvention = BusinessDayConvention.MODIFIED_FOLLOWING
    first_coupon_date: Optional[date] = None
    penultimate_coupon_date: Optional[date] = None
    redemption_price: float = Field(default=100.0, gt=0)
    amortization_schedule: Optional[dict[date, float]] = None
    call_schedule: Optional[dict[date, float]] = None
    # Demand elasticity parameters: Q(P) = Q0 * (P / P0)^(-epsilon)
    base_demand_notional: float = Field(default=1_000_000.0, gt=0)
    price_elasticity: float = Field(default=1.8, ge=0.0)

    @field_validator("maturity_date")
    @classmethod
    def check_maturity(cls, v: date, info):
        if "issue_date" in info.data and v <= info.data["issue_date"]:
            raise ValueError("maturity_date must be strictly after issue_date")
        return v


class MarketCurve(BaseModel):
    valuation_date: date
    tenors: list[float]
    zero_rates: list[float]

    @field_validator("zero_rates")
    @classmethod
    def check_lengths(cls, v: list[float], info):
        if "tenors" in info.data and len(v) != len(info.data["tenors"]):
            raise ValueError("tenors and zero_rates must have identical length")
        if len(v) == 0:
            raise ValueError("Curve must contain at least one tenor point")
        return v

    def discount_factors(self, times: np.ndarray, spread: float = 0.0) -> np.ndarray:
        t_arr = np.asarray(self.tenors, dtype=np.float64)
        r_arr = np.asarray(self.zero_rates, dtype=np.float64)
        interp_rates = np.interp(times, t_arr, r_arr) + spread
        return np.exp(-interp_rates * times)


class PricingResult(BaseModel):
    isin: str
    settlement_date: date
    dirty_price: float
    clean_price: float
    accrued_interest: float
    ytm: float
    z_spread_bps: float
    macaulay_duration: float
    modified_duration: float
    convexity: float
    dv01: float
    price_elasticity_of_demand: float
    marginal_demand_delta: float
    revenue_sensitivity: float
    cash_flows: list[CashFlow]
