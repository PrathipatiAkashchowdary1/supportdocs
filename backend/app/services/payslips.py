import calendar
from datetime import date

from app.services import app_settings

MAX_PAYSLIP_MONTHS = 100


def month_working_days(year: int, month: int) -> int:
    """Count Monday-Friday days, excluding the public holidays configured in Settings (that fall on a weekday)."""
    holidays: set[date] = set()
    for holiday_month, day in app_settings.current().holidays:
        try:
            holidays.add(date(year, holiday_month, day))
        except ValueError:  # e.g. 29 Feb in a non-leap year
            continue
    return sum(
        1
        for day in range(1, calendar.monthrange(year, month)[1] + 1)
        if (current := date(year, month, day)).weekday() < 5 and current not in holidays
    )


def month_calendar_days(year: int, month: int) -> int:
    """Return the number of calendar days in a month."""
    return calendar.monthrange(year, month)[1]


def month_range(start: date, end: date) -> list[date]:
    """Return the first day of each month in an inclusive range of at most 100 months."""
    start = start.replace(day=1)
    end = end.replace(day=1)
    count = (end.year - start.year) * 12 + end.month - start.month + 1
    if count < 1 or count > MAX_PAYSLIP_MONTHS:
        return []
    return [
        date(start.year + (start.month - 1 + offset) // 12, (start.month - 1 + offset) % 12 + 1, 1)
        for offset in range(count)
    ]
