from datetime import date
import math
import pytest
import numpy as np

from bond_engine import (
    BondPricingEngine,
    BondSpec,
    MarketCurve,
    DayCountConvention,
    BusinessDayConvention,
    Frequency,
)
from bond_engine.conventions import year_fraction


@pytest.fixture
def flat_curve():
    return MarketCurve(
        valuation_date=date(2026, 5, 15),
        tenors=[0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0],
        zero_rates=[0.065, 0.065, 0.065, 0.065, 0.065, 0.065, 0.065],
    )


def test_invariant_clean_dirty_accrued_parity(flat_curve):
    """Invariant 1: Dirty Price == Clean Price + Accrued Interest to 1e-8 precision."""
    bond = BondSpec(
        isin="INE001A01036",
        face_value=100.0,
        coupon_rate=0.0725,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2031, 1, 15),
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCountConvention.THIRTY_360_US,
    )
    engine = BondPricingEngine()
    res = engine.price_bond(bond, flat_curve)
    assert math.isclose(
        res.dirty_price,
        res.clean_price + res.accrued_interest,
        rel_tol=0.0,
        abs_tol=1e-8,
    )


def test_invariant_par_bond_ytm_equals_coupon():
    """Invariant 2: On coupon date, a bond priced at par (100.0) has YTM == Coupon Rate."""
    settle = date(2026, 6, 15)
    curve = MarketCurve(
        valuation_date=settle,
        tenors=[1.0, 5.0, 10.0],
        zero_rates=[0.07, 0.07, 0.07],
    )
    bond = BondSpec(
        isin="INE002A01018",
        face_value=100.0,
        coupon_rate=0.075,
        issue_date=date(2025, 6, 15),
        maturity_date=date(2030, 6, 15),
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCountConvention.THIRTY_360_US,
        business_day_convention=BusinessDayConvention.UNADJUSTED,
    )
    engine = BondPricingEngine()
    res = engine.price_bond(bond, curve, settlement_date=settle, market_clean_price=100.0)
    assert math.isclose(res.accrued_interest, 0.0, abs_tol=1e-10)
    assert math.isclose(res.ytm, 0.075, abs_tol=1e-7)


def test_invariant_ytm_zspread_roundtrip(flat_curve):
    """Invariant 3: Solving Z-spread from model price recovers exact input Z-spread."""
    bond = BondSpec(
        isin="INE003B07122",
        face_value=100.0,
        coupon_rate=0.081,
        issue_date=date(2023, 3, 10),
        maturity_date=date(2029, 3, 10),
        frequency=Frequency.QUARTERLY,
        day_count=DayCountConvention.ACT_365F,
    )
    engine = BondPricingEngine()
    input_spread_bps = 145.5
    p1 = engine.price_bond(bond, flat_curve, z_spread_bps=input_spread_bps)
    p2 = engine.price_bond(bond, flat_curve, market_clean_price=p1.clean_price)
    assert math.isclose(p2.z_spread_bps, input_spread_bps, abs_tol=1e-4)
    assert math.isclose(p2.ytm, p1.ytm, abs_tol=1e-7)


def test_invariant_duration_convexity_taylor_approximation(flat_curve):
    """Invariant 4: Second-order Taylor expansion matches full revaluation under parallel shift."""
    bond = BondSpec(
        isin="INE004C08099",
        face_value=100.0,
        coupon_rate=0.068,
        issue_date=date(2022, 8, 1),
        maturity_date=date(2032, 8, 1),
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCountConvention.ACT_ACT_ISDA,
    )
    engine = BondPricingEngine()
    base = engine.price_bond(bond, flat_curve)

    # Bump YTM by +10 bps directly using analytical formula check
    dy = 0.0010
    cf_amounts = np.array([c.total_amount for c in base.cash_flows])
    cf_times = np.array([c.time_from_settlement for c in base.cash_flows])
    p_up = engine._dirty_price_from_ytm(cf_amounts, cf_times, base.ytm + dy, 2)
    p_dn = engine._dirty_price_from_ytm(cf_amounts, cf_times, base.ytm - dy, 2)

    p_0 = engine._dirty_price_from_ytm(cf_amounts, cf_times, base.ytm, 2)
    fd_mod_dur = -(p_up - p_dn) / (2 * dy * p_0)
    fd_conv = (p_up + p_dn - 2 * p_0) / ((dy ** 2) * p_0)

    assert math.isclose(base.modified_duration, fd_mod_dur, rel_tol=1e-5)
    assert math.isclose(base.convexity, fd_conv, rel_tol=1e-4)


def test_day_count_conventions_edge_cases():
    """Invariant 5: Leap year ISDA split and 30/360 US EOM rules."""
    # Leap year boundary: 2024 is leap (366), 2025 is non-leap (365)
    yf_isda = year_fraction(
        date(2024, 7, 1),
        date(2025, 7, 1),
        DayCountConvention.ACT_ACT_ISDA,
    )
    expected = (184 / 366.0) + (181 / 365.0)
    assert math.isclose(yf_isda, expected, abs_tol=1e-12)

    # 30/360 Feb EOM rule
    yf_30360 = year_fraction(
        date(2025, 2, 28),
        date(2025, 3, 31),
        DayCountConvention.THIRTY_360_US,
    )
    assert math.isclose(yf_30360, 30.0 / 360.0, abs_tol=1e-12)


def test_amortizing_and_stub_bond(flat_curve):
    """Invariant 6: Amortizing principal + irregular short first stub preserves cash-flow conservation."""
    bond = BondSpec(
        isin="INE005D09111",
        face_value=100.0,
        coupon_rate=0.08,
        issue_date=date(2026, 2, 1),
        first_coupon_date=date(2026, 6, 15),
        maturity_date=date(2028, 6, 15),
        frequency=Frequency.SEMI_ANNUAL,
        day_count=DayCountConvention.ACT_365F,
        amortization_schedule={
            date(2027, 6, 15): 25.0,
            date(2027, 12, 15): 25.0,
        },
    )
    engine = BondPricingEngine()
    res = engine.price_bond(bond, flat_curve, settlement_date=date(2026, 5, 15))
    total_principal_repaid = sum(cf.principal_amount for cf in res.cash_flows)
    assert math.isclose(total_principal_repaid, 100.0, abs_tol=1e-9)
    assert len(res.cash_flows) == 5


def test_price_elasticity_of_demand_monotonicity(flat_curve):
    """Invariant 7: Higher bond price reduces institutional demand for positive elasticity."""
    bond = BondSpec(
        isin="INE006E01029",
        face_value=100.0,
        coupon_rate=0.075,
        issue_date=date(2024, 1, 1),
        maturity_date=date(2029, 1, 1),
        base_demand_notional=10_000_000.0,
        price_elasticity=2.2,
    )
    engine = BondPricingEngine()
    low_px = engine.price_bond(bond, flat_curve, market_clean_price=96.0)
    high_px = engine.price_bond(bond, flat_curve, market_clean_price=104.0)

    assert low_px.marginal_demand_delta < 0.0
    assert abs(low_px.marginal_demand_delta) > abs(high_px.marginal_demand_delta)
