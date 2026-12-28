"""Lounaslistan voimassaolon tarkistus lähteen tietojen perusteella."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Europe/Helsinki")
WEEKDAY_KEYS = (
    "monday", "tuesday", "wednesday", "thursday",
    "friday", "saturday", "sunday",
)

WEEK_RE = re.compile(r"\bVIIKKO\s+(\d{1,2})\b", re.IGNORECASE)

# Esim. 7.-11.12.2026, 28.12.-1.1., 28.12.2026 – 1.1.2027.
DATE_RANGE_RE = re.compile(
    r"(?<!\d)(?P<sd>\d{1,2})\."
    r"(?:(?P<sm>\d{1,2})\.(?P<sy>\d{4})?)?"
    r"\s*[-–—]\s*"
    r"(?P<ed>\d{1,2})\.(?P<em>\d{1,2})\.(?P<ey>\d{4})?"
    r"(?!\d)"
)


class MenuUnavailableError(ValueError):
    """Lähteen lista ei ole käyttökelpoinen tällä viikolla."""

    status = "unavailable"


class StaleMenuError(MenuUnavailableError):
    status = "stale"


class UnverifiedMenuError(MenuUnavailableError):
    status = "unverified"


def today_in_finland() -> date:
    return datetime.now(TIMEZONE).date()


def monday_of(today: date) -> date:
    return today - timedelta(days=today.weekday())


def verify_date_range(text: str, today: date) -> tuple[date, date] | None:
    """Varmista, että tekstissä oleva päivämääräväli kuuluu nykyiseen viikkoon.

    Vuodettomat päivämäärät verrataan nykyviikon todellisiin kalenteripäiviin;
    eksplisiittisiä vuosia ei arvata.
    """
    match = DATE_RANGE_RE.search(text)
    if not match:
        return None

    g = match.groupdict()
    week_days = [monday_of(today) + timedelta(days=i) for i in range(7)]

    def find_day(day, month, year):
        return next((
            d for d in week_days
            if d.day == int(day)
            and d.month == int(month)
            and (year is None or d.year == int(year))
        ), None)

    start = find_day(g["sd"], g["sm"] or g["em"], g["sy"])
    end = find_day(g["ed"], g["em"], g["ey"])

    if start is None or end is None or start > end:
        raise StaleMenuError(
            f"Menu date range does not match the current week: {match.group(0)}"
        )

    return start, end


def validate_menu_week(
    restaurant: dict,
    today: date | None = None,
    *,
    allow_undated: bool = False,
) -> str | None:
    """Palauta validoidun ISO-viikon maanantai tai None toistuvalle listalle.

    Päiväämättömän listan salliminen ei ohita lähteen mahdollisia
    viikkonumeroita tai päivämääriä.
    """

    today = today or today_in_finland()
    week = today.isocalendar().week
    label = str(restaurant.get("week") or "")
    match = WEEK_RE.search(label)

    if not match and (not allow_undated or label.strip()):
        raise UnverifiedMenuError(f"Cannot determine menu week: {label!r}")

    if match and int(match.group(1)) != week:
        raise StaleMenuError(
            f"Menu week={match.group(1)}, current week={week}"
        )

    monday = monday_of(today)
    range_dates = verify_date_range(label, today)

    day_info = restaurant.get("day_info") or {}
    if not isinstance(day_info, dict):
        raise ValueError("Invalid day_info")

    explicit_days = set()

    for key, info in day_info.items():
        if not isinstance(info, dict):
            raise ValueError(f"Invalid day_info for {key}")

        raw_date = info.get("date")
        if not raw_date:
            continue

        if key not in WEEKDAY_KEYS:
            raise ValueError(f"Unknown weekday: {key}")

        try:
            actual = date.fromisoformat(raw_date)
        except (ValueError, TypeError) as exc:
            raise UnverifiedMenuError(
                f"Invalid menu date for {key}: {raw_date!r}"
            ) from exc

        expected = monday + timedelta(days=WEEKDAY_KEYS.index(key))
        if actual != expected:
            raise StaleMenuError(
                f"{key}: menu date={actual}, expected={expected}"
            )

        explicit_days.add(key)

    # Päivämääräväli tai kaikkien ei-tyhjien päivien päivämäärät.
    # Pelkkä viikkonumero ei riitä erottamaan eri vuosia.
    populated_days = {
        key for key, meals in restaurant.get("days", {}).items() if meals
    }
    if range_dates is None and (
        not populated_days or not populated_days.issubset(explicit_days)
    ):
        if allow_undated:
            # Lähteen ilmoittamat päivämäärät ja viikkonumerot on jo
            # tarkastettu. Ajankohtaa ei kuitenkaan väitetä vahvistetuksi.
            return None

        raise UnverifiedMenuError(
            "Menu dates are missing or incomplete"
        )

    return monday.isoformat()

