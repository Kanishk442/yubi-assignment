from datetime import date, timedelta
from enum import Enum
import calendar


class DayCountConvention(str, Enum):
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT_ISDA"
    ACT_ACT_ICMA = "ACT/ACT_ICMA"
    THIRTY_360_US = "30/360_US"
    THIRTY_E_360 = "30E/360"


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


class Frequency(int, Enum):
    ZERO = 0
    ANNUAL = 1
    SEMI_ANNUAL = 2
    QUARTERLY = 4
    MONTHLY = 12


def is_business_day(d: date, holidays: set[date] | None = None) -> bool:
    if d.weekday() >= 5:
        return False
    if holidays and d in holidays:
        return False
    return True


def adjust_business_day(
    d: date,
    bdc: BusinessDayConvention,
    holidays: set[date] | None = None,
) -> date:
    if bdc == BusinessDayConvention.UNADJUSTED or is_business_day(d, holidays):
        return d

    if bdc == BusinessDayConvention.FOLLOWING:
        curr = d
        while not is_business_day(curr, holidays):
            curr += timedelta(days=1)
        return curr

    if bdc == BusinessDayConvention.PRECEDING:
        curr = d
        while not is_business_day(curr, holidays):
            curr -= timedelta(days=1)
        return curr

    if bdc == BusinessDayConvention.MODIFIED_FOLLOWING:
        curr = d
        while not is_business_day(curr, holidays):
            curr += timedelta(days=1)
        if curr.month != d.month:
            curr = d
            while not is_business_day(curr, holidays):
                curr -= timedelta(days=1)
        return curr

    raise ValueError(f"Unsupported BusinessDayConvention: {bdc}")


def _is_eom(d: date) -> bool:
    return d.day == calendar.monthrange(d.year, d.month)[1]


def year_fraction(
    start: date,
    end: date,
    convention: DayCountConvention,
    ref_start: date | None = None,
    ref_end: date | None = None,
    frequency: int = 2,
) -> float:
    if end < start:
        raise ValueError(f"End date {end} cannot precede start date {start}")
    if end == start:
        return 0.0

    if convention == DayCountConvention.ACT_360:
        return (end - start).days / 360.0

    if convention == DayCountConvention.ACT_365F:
        return (end - start).days / 365.0

    if convention == DayCountConvention.ACT_ACT_ISDA:
        if start.year == end.year:
            denom = 366.0 if calendar.isleap(start.year) else 365.0
            return (end - start).days / denom
        total = 0.0
        y1_end = date(start.year + 1, 1, 1)
        denom1 = 366.0 if calendar.isleap(start.year) else 365.0
        total += (y1_end - start).days / denom1

        for y in range(start.year + 1, end.year):
            total += 1.0

        y2_start = date(end.year, 1, 1)
        denom2 = 366.0 if calendar.isleap(end.year) else 365.0
        total += (end - y2_start).days / denom2
        return total

    if convention == DayCountConvention.ACT_ACT_ICMA:
        r_start = ref_start or start
        r_end = ref_end or end
        period_days = (r_end - r_start).days
        if period_days <= 0:
            return (end - start).days / 365.0
        freq = frequency if frequency > 0 else 1
        return (end - start).days / (freq * period_days)

    if convention == DayCountConvention.THIRTY_360_US:
        d1, m1, y1 = start.day, start.month, start.year
        d2, m2, y2 = end.day, end.month, end.year

        if m1 == 2 and _is_eom(start):
            if m2 == 2 and _is_eom(end):
                d2 = 30
            d1 = 30
        if d2 == 31 and d1 >= 30:
            d2 = 30
        if d1 == 31:
            d1 = 30
        return ((360 * (y2 - y1)) + (30 * (m2 - m1)) + (d2 - d1)) / 360.0

    if convention == DayCountConvention.THIRTY_E_360:
        d1 = 30 if start.day == 31 else start.day
        d2 = 30 if end.day == 31 else end.day
        return (
            (360 * (end.year - start.year))
            + (30 * (end.month - start.month))
            + (d2 - d1)
        ) / 360.0

    raise ValueError(f"Unsupported DayCountConvention: {convention}")
