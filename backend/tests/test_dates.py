import datetime as dt

from navigator.engine.dates import add_years, age_on, in_due_window, next_due_window_start, partial_bounds, season_start


def test_age_boundaries():
    dob = dt.date(1961, 12, 6)
    assert age_on(dob, dt.date(2026, 12, 5)) == 64      # the day before the 65th birthday
    assert age_on(dob, dt.date(2026, 12, 6)) == 65      # "ab 65 Jahren" = from the birthday


def test_leap_day():
    assert add_years(dt.date(2016, 2, 29), 10) == dt.date(2026, 2, 28)
    assert age_on(dt.date(2008, 2, 29), dt.date(2024, 2, 28)) == 15
    assert age_on(dt.date(2008, 2, 29), dt.date(2024, 2, 29)) == 16


def test_partial_bounds():
    assert partial_bounds(1977, None) == (dt.date(1977, 1, 1), dt.date(1977, 12, 31))
    assert partial_bounds(2024, 2) == (dt.date(2024, 2, 1), dt.date(2024, 2, 29))


def test_season():
    assert season_start(dt.date(2026, 12, 5)) == dt.date(2026, 9, 1)
    assert season_start(dt.date(2027, 3, 1)) == dt.date(2026, 9, 1)
    assert in_due_window(dt.date(2026, 10, 15)) and in_due_window(dt.date(2027, 3, 31))
    assert not in_due_window(dt.date(2026, 10, 14)) and not in_due_window(dt.date(2027, 4, 1))
    assert next_due_window_start(dt.date(2026, 6, 1)) == dt.date(2026, 10, 15)
