"""Dates as plain 'YYYY-MM-DD' text: how deadlines are stored, compared and shown."""

from datetime import date, datetime
from compago.i18n import tr

WEEKDAYS_SHORT = [tr("Mo"), tr("Di"), tr("Mi"), tr("Do"), tr("Fr"), tr("Sa"), tr("So")]


def today():
    return date.today().isoformat()


def clean_date(value):
    """Accept None/'' (no date), a date, or 'YYYY-MM-DD'. Anything else raises ValueError."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.isoformat()
    return date.fromisoformat(str(value)).isoformat()


def days_until(value, today_value=None):
    """Whole days from today to the date (negative = past), or None without a date."""
    if not value:
        return None
    base = date.fromisoformat(today_value or today())
    return (date.fromisoformat(value) - base).days


def short(value, today_value=None):
    """Human text for a due date: 'Heute', 'Morgen', 'Gestern', 'Fr 04.12.', or ''."""
    days = days_until(value, today_value)
    if days is None:
        return ""
    if days == 0:
        return tr("Heute")
    if days == 1:
        return tr("Morgen")
    if days == -1:
        return tr("Gestern")
    d = date.fromisoformat(value)
    text = f"{WEEKDAYS_SHORT[d.weekday()]} {d.day:02d}.{d.month:02d}."
    base_year = date.fromisoformat(today_value or today()).year
    return text + (str(d.year) if d.year != base_year else "")
