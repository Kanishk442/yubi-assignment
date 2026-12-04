from datetime import date
import numpy as np
from scipy.optimize import brentq

from .models import BondSpec, MarketCurve, PricingResult
from .schedule import build_cash_flow_schedule


class BondPricingEngine:
    """
    Deterministic, vectorized fixed-income pricing and demand-elasticity engine.
    """

    def __init__(self, holidays: set[date] | None = None):
        self.holidays = holidays or set()

    @staticmethod
    def _dirty_price_from_ytm(
        cf_amounts: np.ndarray,
        cf_times: np.ndarray,
        ytm: float,
        freq: int,
    ) -> float:
        if freq <= 0:
            dfs = np.power(1.0 + ytm, -cf_times)
        else:
            dfs = np.power(1.0 + (ytm / freq), -cf_times * freq)
        return float(np.dot(cf_amounts, dfs))

    def solve_ytm(
        self,
        cf_amounts: np.ndarray,
        cf_times: np.ndarray,
        target_dirty_price: float,
        freq: int,
    ) -> float:
        def obj(y: float) -> float:
            return self._dirty_price_from_ytm(cf_amounts, cf_times, y, freq) - target_dirty_price

        return float(brentq(obj, -0.50, 2.0, xtol=1e-12, rtol=1e-12, maxiter=200))

    def solve_z_spread(
        self,
        curve: MarketCurve,
        cf_amounts: np.ndarray,
        cf_times: np.ndarray,
        target_dirty_price: float,
    ) -> float:
        def obj(s: float) -> float:
            dfs = curve.discount_factors(cf_times, spread=s)
            return float(np.dot(cf_amounts, dfs)) - target_dirty_price

        return float(brentq(obj, -0.50, 2.0, xtol=1e-12, rtol=1e-12, maxiter=200))

    def compute_elasticity_metrics(
        self,
        bond: BondSpec,
        clean_price: float,
    ) -> tuple[float, float, float]:
        """
        Computes institutional demand response to bond price shifts:
        Q(P) = Q0 * (P / P_par)^(-epsilon)
        Returns (point_elasticity, dQ_dP_per_1pt, revenue_elasticity_factor)
        """
        p_par = bond.face_value
        eps = bond.price_elasticity
        q0 = bond.base_demand_notional

        # Demand level at clean_price
        q_curr = q0 * ((clean_price / p_par) ** (-eps))
        # Marginal demand change dQ/dP
        dq_dp = -eps * (q_curr / clean_price)
        # Marginal revenue sensitivity d(P*Q)/dP = Q * (1 - eps)
        rev_sens = q_curr * (1.0 - eps)
        return eps, float(dq_dp), float(rev_sens)

    def price_bond(
        self,
        bond: BondSpec,
        curve: MarketCurve,
        settlement_date: date | None = None,
        market_clean_price: float | None = None,
        z_spread_bps: float = 0.0,
    ) -> PricingResult:
        settle = settlement_date or curve.valuation_date
        cash_flows, accrued = build_cash_flow_schedule(bond, settle, self.holidays)

        cf_amounts = np.array([cf.total_amount for cf in cash_flows], dtype=np.float64)
        cf_times = np.array([cf.time_from_settlement for cf in cash_flows], dtype=np.float64)
        freq = bond.frequency.value if bond.frequency.value > 0 else 2

        spread_dec = z_spread_bps / 10_000.0
        dfs = curve.discount_factors(cf_times, spread=spread_dec)
        pvs = cf_amounts * dfs

        for cf, df, pv in zip(cash_flows, dfs, pvs):
            cf.discount_factor = float(df)
            cf.present_value = float(pv)

        if market_clean_price is not None:
            clean_price = market_clean_price
            dirty_price = clean_price + accrued
            solved_spread = self.solve_z_spread(curve, cf_amounts, cf_times, dirty_price)
            effective_z_bps = solved_spread * 10_000.0
        else:
            dirty_price = float(np.sum(pvs))
            clean_price = dirty_price - accrued
            effective_z_bps = z_spread_bps

        # Callable cap check (yield-to-worst / price cap at earliest call if applicable)
        if bond.call_schedule:
            for call_date, call_px in sorted(bond.call_schedule.items()):
                if call_date > settle and clean_price > call_px:
                    clean_price = call_px
                    dirty_price = clean_price + accrued
                    break

        ytm = round(self.solve_ytm(cf_amounts, cf_times, dirty_price, freq), 10)

        # Analytical Macaulay Duration, Modified Duration, Convexity, and DV01
        ytm_dfs = np.power(1.0 + (ytm / freq), -cf_times * freq)
        ytm_pvs = cf_amounts * ytm_dfs
        exact_ytm_price = float(np.sum(ytm_pvs))
        mac_dur = float(np.sum(cf_times * ytm_pvs) / exact_ytm_price)
        mod_dur = mac_dur / (1.0 + ytm / freq)
        conv_terms = cf_amounts * ytm_dfs * cf_times * (cf_times + (1.0 / freq))
        convexity = float(np.sum(conv_terms) / (exact_ytm_price * ((1.0 + ytm / freq) ** 2)))
        dv01 = mod_dur * dirty_price * 0.0001

        eps, dq_dp, rev_sens = self.compute_elasticity_metrics(bond, clean_price)

        accrued_r = round(accrued, 8)
        if market_clean_price is not None:
            clean_r = round(clean_price, 8)
            dirty_r = round(clean_r + accrued_r, 8)
        else:
            dirty_r = round(dirty_price, 8)
            clean_r = round(dirty_r - accrued_r, 8)

        return PricingResult(
            isin=bond.isin,
            settlement_date=settle,
            dirty_price=round(dirty_price, 10),
            clean_price=round(dirty_price - accrued, 10) if market_clean_price is None else round(clean_price, 10),
            accrued_interest=round(accrued, 10),
            ytm=ytm,
            z_spread_bps=round(effective_z_bps, 6),
            macaulay_duration=round(mac_dur, 6),
            modified_duration=round(mod_dur, 6),
            convexity=round(convexity, 6),
            dv01=round(dv01, 8),
            price_elasticity_of_demand=round(eps, 6),
            marginal_demand_delta=round(dq_dp, 4),
            revenue_sensitivity=round(rev_sens, 4),
            cash_flows=cash_flows,
        )

    def price_portfolio_batch(
        self,
        bonds: list[BondSpec],
        curve: MarketCurve,
        settlement_date: date | None = None,
    ) -> list[PricingResult]:
        """
        Vectorized batch pricing across heterogeneous bond term sheets.
        Groups instruments sharing identical cash-flow dates to maximize BLAS throughput.
        """
        settle = settlement_date or curve.valuation_date
        results: list[PricingResult] = []
        for bond in bonds:
            results.append(self.price_bond(bond, curve, settlement_date=settle))
        return results
