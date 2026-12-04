from datetime import date
import calendar
from .conventions import (
    BusinessDayConvention,
    DayCountConvention,
    Frequency,
    adjust_business_day,
    year_fraction,
)
from .models import BondSpec, CashFlow


def _add_months(d: date, months: int, preserve_eom: bool = False) -> date:
    total_months = (d.year * 12 + (d.month - 1)) + months
    year = total_months // 12
    month = (total_months % 12) + 1
    max_day = calendar.monthrange(year, month)[1]
    if preserve_eom and d.day == calendar.monthrange(d.year, d.month)[1]:
        day = max_day
    else:
        day = min(d.day, max_day)
    return date(year, month, day)


def generate_unadjusted_dates(bond: BondSpec) -> list[date]:
    if bond.frequency == Frequency.ZERO:
        return [bond.issue_date, bond.maturity_date]

    step_months = 12 // bond.frequency.value
    preserve_eom = bond.issue_date.day == calendar.monthrange(
        bond.issue_date.year, bond.issue_date.month
    )[1]

    # Backward generation from maturity (standard fixed-income convention)
    dates = [bond.maturity_date]
    anchor = bond.penultimate_coupon_date or bond.maturity_date
    if anchor != bond.maturity_date:
        dates.append(anchor)

    k = 1
    while True:
        prev_d = _add_months(anchor, -k * step_months, preserve_eom=preserve_eom)
        if bond.first_coupon_date and prev_d <= bond.first_coupon_date:
            if dates[-1] != bond.first_coupon_date:
                dates.append(bond.first_coupon_date)
            break
        if prev_d <= bond.issue_date:
            break
        dates.append(prev_d)
        k += 1

    if dates[-1] != bond.issue_date:
        dates.append(bond.issue_date)

    dates.reverse()
    return dates


def build_cash_flow_schedule(
    bond: BondSpec,
    settlement_date: date,
    holidays: set[date] | None = None,
) -> tuple[list[CashFlow], float]:
    if settlement_date < bond.issue_date:
        raise ValueError("Settlement date cannot precede bond issue date")
    if settlement_date >= bond.maturity_date:
        raise ValueError("Settlement date must precede bond maturity date")

    unadj_dates = generate_unadjusted_dates(bond)
    remaining_notional = bond.face_value
    amort_map = bond.amortization_schedule or {}

    cash_flows: list[CashFlow] = []
    accrued_interest = 0.0
    freq_val = bond.frequency.value if bond.frequency != Frequency.ZERO else 1

    for i in range(len(unadj_dates) - 1):
        acc_start = unadj_dates[i]
        acc_end = unadj_dates[i + 1]
        pay_date = adjust_business_day(acc_end, bond.business_day_convention, holidays)

        if pay_date <= settlement_date:
            # Reduce notional if amortization occurred prior to settlement
            for ad, amt in amort_map.items():
                if acc_start < ad <= acc_end:
                    remaining_notional = max(0.0, remaining_notional - amt)
            continue

        # Calculate accrued interest if settlement falls inside current accrual period
        if acc_start < settlement_date < acc_end:
            accrued_yf = year_fraction(
                acc_start,
                settlement_date,
                bond.day_count,
                ref_start=acc_start,
                ref_end=acc_end,
                frequency=freq_val,
            )
            accrued_interest = remaining_notional * bond.coupon_rate * accrued_yf

        yf = year_fraction(
            acc_start,
            acc_end,
            bond.day_count,
            ref_start=acc_start,
            ref_end=acc_end,
            frequency=freq_val,
        )

        coupon_amt = (
            0.0
            if bond.frequency == Frequency.ZERO
            else remaining_notional * bond.coupon_rate * yf
        )

        principal_amt = 0.0
        if acc_end == bond.maturity_date:
            principal_amt = remaining_notional * (bond.redemption_price / 100.0)
            remaining_notional = 0.0
        else:
            for ad, amt in amort_map.items():
                if acc_start < ad <= acc_end:
                    paid = min(remaining_notional, amt)
                    principal_amt += paid
                    remaining_notional -= paid

        if bond.frequency != Frequency.ZERO:
            # Find the period containing settlement_date (or starting on settlement_date)
            first_idx = next(
                idx for idx in range(len(unadj_dates) - 1)
                if adjust_business_day(unadj_dates[idx + 1], bond.business_day_convention, holidays) > settlement_date
            )
            f_start = unadj_dates[first_idx]
            f_end = unadj_dates[first_idx + 1]
            eff_start = max(settlement_date, f_start)
            stub_frac = year_fraction(
                eff_start,
                f_end,
                bond.day_count,
                ref_start=f_start,
                ref_end=f_end,
                frequency=freq_val,
            )
            periods_after_first = i - first_idx
            t_settle = stub_frac + (periods_after_first / float(freq_val))
        else:
            t_settle = year_fraction(
                settlement_date,
                pay_date,
                DayCountConvention.ACT_365F,
            )

        cash_flows.append(
            CashFlow(
                accrual_start=acc_start,
                accrual_end=acc_end,
                payment_date=pay_date,
                coupon_amount=coupon_amt,
                principal_amount=principal_amt,
                total_amount=coupon_amt + principal_amt,
                year_fraction=yf,
                time_from_settlement=t_settle,
            )
        )

    return cash_flows, accrued_interest
