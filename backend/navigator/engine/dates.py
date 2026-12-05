"""Age and interval arithmetic.

Age boundaries follow D02 p.3: "ab 65 Jahren" = from the 65th birthday;
"Alter 16-24" = from the 16th birthday to the day before the 25th.
Adding years to 29 February gives 28 February in non-leap years (dateutil).
"""
from __future__ import annotations

import calendar
import datetime as dt

from dateutil.relativedelta import relativedelta


def age_on(dob: dt.date, day: dt.date) -> int:
    return relativedelta(day, dob).years


def birthday(dob: dt.date, years: int) -> dt.date:
    return dob + relativedelta(years=years)


def add_years(day: dt.date, years: int) -> dt.date:
    return day + relativedelta(years=years)


def add_months(day: dt.date, months: int) -> dt.date:
    return day + relativedelta(months=months)


def add_weeks(day: dt.date, weeks: int) -> dt.date:
    return day + dt.timedelta(weeks=weeks)


def partial_bounds(year: int, month: int | None) -> tuple[dt.date, dt.date]:
    if month is None:
        return dt.date(year, 1, 1), dt.date(year, 12, 31)
    last = calendar.monthrange(year, month)[1]
    return dt.date(year, month, 1), dt.date(year, month, last)


# Autumn/winter season for influenza and COVID-19.
# D01 gives only the ideal window (mid-October onwards). Coded decision, open with the
# mentors: a dose given on or after 1 September counts for the season; a dose is "due now"
# from 15 October to 31 March, otherwise "not yet, from 15 October".
SEASON_COUNT_MONTH = 9
SEASON_DUE_START = (10, 15)
SEASON_DUE_END = (3, 31)


def season_start(ref: dt.date) -> dt.date:
    year = ref.year if ref.month >= SEASON_COUNT_MONTH else ref.year - 1
    return dt.date(year, SEASON_COUNT_MONTH, 1)


def in_due_window(day: dt.date) -> bool:
    m, d = day.month, day.day
    return (m, d) >= SEASON_DUE_START or (m, d) <= SEASON_DUE_END


def next_due_window_start(day: dt.date) -> dt.date:
    """First day >= day that lies in the due window."""
    if in_due_window(day):
        return day
    return dt.date(day.year, *SEASON_DUE_START)
