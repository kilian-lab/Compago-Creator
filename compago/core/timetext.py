"""Time-of-day texts without changing the system locale (pure Python, translated with tr)."""

from compago.i18n import tr

WEEKDAYS = [tr("Montag"), tr("Dienstag"), tr("Mittwoch"), tr("Donnerstag"), tr("Freitag"), tr("Samstag"), tr("Sonntag")]
MONTHS = [tr("Januar"), tr("Februar"), tr("März"), tr("April"), tr("Mai"), tr("Juni"), tr("Juli"), tr("August"),
          tr("September"), tr("Oktober"), tr("November"), tr("Dezember")]


def greeting_for(hour):
    if 5 <= hour < 11:
        return tr("Guten Morgen")
    if 11 <= hour < 18:
        return tr("Guten Tag")
    return tr("Guten Abend")


def format_date(now):
    """e.g. 'Samstag, 28. November 2026 · 19:54'."""
    return (tr("{weekday}, {day}. {month} {year}", weekday=WEEKDAYS[now.weekday()], day=now.day,
               month=MONTHS[now.month - 1], year=now.year) + f" · {now:%H:%M}")
