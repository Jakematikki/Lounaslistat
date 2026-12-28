from __future__ import annotations

import re
from datetime import date, timedelta

from bs4 import BeautifulSoup, Tag
from bs4.element import NavigableString

from common.http_client import create_session, get
from common.menu_validation import (
    DATE_RANGE_RE, WEEK_RE, WEEKDAY_KEYS, StaleMenuError,
    monday_of, today_in_finland, verify_date_range,
)


URL = "https://beefandgrill.fi/"
RESTAURANT_NAME = "Beef & Grill"

DAY_MAP = {
    "maanantai": "monday",
    "tiistai": "tuesday",
    "keskiviikko": "wednesday",
    "torstai": "thursday",
    "perjantai": "friday",
}

DAY_TITLE_RE = re.compile(
    r"^(maanantai|tiistai|keskiviikko|torstai|perjantai)"
    r"(?:\s+(\d{1,2})\.(\d{1,2})\.(\d{4})?)?$",
    re.IGNORECASE,
)

PRICE_RE = re.compile(
    r"(?P<price>\d+[,.]\d{2})\s*€?"
)


def clean(value: str) -> str:
    return re.sub(
        r"\s+",
        " ",
        value.replace("\xa0", " ")
    ).strip()


def format_price(value: str) -> str | None:
    match = PRICE_RE.search(value)

    if not match:
        return None

    return (
        match.group("price")
        .replace(".", ",")
        + " €"
    )


def find_lunch_heading(
    soup: BeautifulSoup
) -> Tag:

    for heading in soup.find_all(
        ["h1", "h2"]
    ):
        if clean(
            heading.get_text(
                " ",
                strip=True
            )
        ).casefold() == "lounas" or re.match(
            r"^lounas(?:\s*[:|–-]|\s+(?:viikko|\d))",
            clean(heading.get_text(" ", strip=True)),
            re.IGNORECASE,
        ):
            return heading

    raise ValueError(
        "Beef & Grill: Lounas heading not found"
    )


def parse_table_row(
    row: Tag
) -> dict | None:

    cells = row.find_all(
        ["td", "th"]
    )

    if not cells:
        return None

    values = [
        clean(
            cell.get_text(
                " ",
                strip=True
            )
        )
        for cell in cells
    ]

    values = [
        value
        for value in values
        if value
    ]

    if not values:
        return None

    #
    # Etsitään hinta mistä tahansa solusta.
    #
    price = None

    for value in values:
        found = format_price(value)

        if found:
            price = found
            break

    #
    # Nimi muodostetaan soluista,
    # jotka eivät ole pelkkää hintaa.
    #
    name_parts = []

    for value in values:

        stripped = PRICE_RE.sub(
            "",
            value
        )

        stripped = clean(stripped)

        if stripped:
            name_parts.append(
                stripped
            )

    name = clean(
        " ".join(name_parts)
    )

    if not name:
        return None

    meal = {
        "name": name,
        "diet": [],
    }

    if price:
        meal["price"] = price

    return meal


def parse_day(
    day_heading: Tag
) -> list[dict]:

    meals = []

    #
    # Kuljetaan elementtejä eteenpäin,
    # kunnes tulee seuraava päiväotsikko
    # tai seuraava pääotsikko.
    #
    for element in day_heading.find_all_next():

        if element is day_heading:
            continue

        if (
            isinstance(element, Tag)
            and element.name in {
                "h1",
                "h2",
            }
        ):
            break

        #
        # Ruokalista näyttää olevan
        # taulukkomuodossa.
        #
        if (
            isinstance(element, Tag)
            and element.name == "tr"
        ):

            meal = parse_table_row(
                element
            )

            if meal:
                meals.append(meal)

    #
    # Estetään mahdolliset duplikaatit.
    #
    unique = []

    for meal in meals:

        if meal not in unique:
            unique.append(meal)

    return unique


def parse_lunch(
    html: str
) -> dict[str, list[dict]]:

    soup = BeautifulSoup(
        html,
        "html.parser"
    )

    lunch_heading = find_lunch_heading(
        soup
    )

    days = {}

    #
    # Etsitään Lounas-otsikon jälkeen
    # Maanantai ... Perjantai.
    #
    for heading in lunch_heading.find_all_next(
        ["h1", "h2"]
    ):

        title = clean(
            heading.get_text(
                " ",
                strip=True
            )
        )

        title_lower = title.casefold()

        #
        # Seuraava H1 päättää lounasosion.
        #
        if (
            heading.name == "h1"
            and title_lower != "lounas"
        ):
            break

        day_match = DAY_TITLE_RE.fullmatch(title)
        if not day_match:
            continue

        day_key = DAY_MAP[day_match.group(1).casefold()]

        meals = parse_day(
            heading
        )

        if not meals:
            raise ValueError(
                "Beef & Grill: "
                f"no meals found for {title}"
            )

        days[day_key] = meals

        print(
            f"    {day_key}: "
            f"{len(meals)} meal(s)"
        )

    missing = [
        day
        for day in DAY_MAP.values()
        if day not in days
    ]

    if missing:
        raise ValueError(
            "Beef & Grill: missing weekdays: "
            + ", ".join(missing)
        )

    days["saturday"] = []
    days["sunday"] = []

    return days


def extract_source_week(
    html: str,
    today: date | None = None,
) -> tuple[str | None, dict]:
    """Varmista ajankohta vain lounasosion omista päivämääristä, jos niitä on.

    Sivun yleiset aukioloajat, HTTP Last-Modified ja hakupäivä eivät
    osoita, mille viikolle ruokalista kuuluu.
    """
    today = today or today_in_finland()
    soup = BeautifulSoup(html, "html.parser")
    lunch_heading = find_lunch_heading(soup)

    # Luetaan otsikko ja lounasosion alku ennen ensimmäistä päiväotsikkoa.
    # Ei lueta muualla sivulla olevia juhlapyhien aukioloaikoja.
    intro = [lunch_heading.get_text(" ", strip=True)]
    for element in lunch_heading.next_elements:
        if isinstance(element, Tag) and element.name in {"h1", "h2"}:
            break
        if (
            isinstance(element, NavigableString)
            and element.parent.name not in {"script", "style", "noscript"}
            and element.parent is not lunch_heading
        ):
            intro.append(str(element))

    intro_text = clean(" ".join(intro))
    week_match = WEEK_RE.search(intro_text)
    current_week = today.isocalendar().week

    if week_match and int(week_match.group(1)) != current_week:
        raise StaleMenuError(
            f"Beef & Grill: source week {week_match.group(1)}, "
            f"current week {current_week}"
        )

    range_match = DATE_RANGE_RE.search(intro_text)
    period = verify_date_range(intro_text, today) if range_match else None

    # Mahdolliset päivämäärät päiväotsikoissa ovat myös lähdetietoa.
    dates = {}
    monday = monday_of(today)
    for heading in lunch_heading.find_all_next(["h1", "h2"]):
        title = clean(heading.get_text(" ", strip=True))
        if heading.name == "h1":
            break
        match = DAY_TITLE_RE.fullmatch(title)
        if not match or not match.group(2):
            continue

        key = DAY_MAP[match.group(1).casefold()]
        expected = monday + timedelta(days=WEEKDAY_KEYS.index(key))
        day, month, year = match.group(2, 3, 4)

        if (
            expected.day != int(day)
            or expected.month != int(month)
            or (year is not None and expected.year != int(year))
        ):
            raise StaleMenuError(
                f"Beef & Grill: outdated source day: {title}"
            )

        dates[key] = {"date": expected.isoformat()}

    if period:
        # Viikkonumero muodostetaan vasta lähteen ajankohdan validoinnin
        # jälkeen, ei pelkän hakupäivän perusteella.
        return f"VIIKKO {current_week} | {range_match.group(0)}", dates

    if set(dates) == set(DAY_MAP.values()):
        friday = monday + timedelta(days=4)
        return (
            f"VIIKKO {current_week} | "
            f"{monday.day}.{monday.month}.{monday.year} - "
            f"{friday.day}.{friday.month}.{friday.year}",
            dates,
        )

    # Toistuva lista: päiväyksen puuttuminen ei ole virhe.
    # Jos lähde ilmoittaa pelkän viikkonumeron tai osan päivistä,
    # säilytetään nekin. Väärä viikko tai päivä on jo hylätty yllä.
    return (f"VIIKKO {current_week}" if week_match else None), dates


def fetch() -> dict:

    print(
        "  Fetching Beef & Grill "
        "weekly menu from beefandgrill.fi..."
    )

    session = create_session()

    response = get(
        session,
        URL,
        read_timeout=90,
        headers={
            "Accept": (
                "text/html,"
                "application/xhtml+xml"
            ),
            "Accept-Language":
                "fi-FI,fi;q=0.9",
        },
    )

    #
    # Pakotetaan UTF-8, ettei sivun
    # ääkkösistä synny mojibakea.
    #
    html = response.content.decode(
        "utf-8",
        errors="replace"
    )

    week, source_dates = extract_source_week(html)

    days = parse_lunch(
        html
    )

    total = sum(
        len(meals)
        for meals in days.values()
    )

    print(
        "  Beef & Grill menu parsing succeeded"
    )

    print(
        f"  Found {total} meal(s)"
    )

    return {
        "name": RESTAURANT_NAME,

        "address":
            "Länsituuli 10, 02100 Espoo",

        "source":
            "https://beefandgrill.fi/#lunch",

        "week":
            week,

        "source_updated":
            response.headers.get("Last-Modified"),

        "prices": [
            {
                "label":
                    "Salaattipöytä",

                "price":
                    "13,50 €",
            }
        ],

        "day_info": {
            day: {
                "start": "10:00",
                "end": "15:00",
                **source_dates.get(day, {}),
            }
            for day in DAY_MAP.values()
        },

        "days": days,
    }


if __name__ == "__main__":

    import json

    result = fetch()

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        )
    )


