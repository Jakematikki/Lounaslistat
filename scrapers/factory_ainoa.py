from __future__ import annotations

import re
from datetime import datetime

from bs4 import BeautifulSoup

from common.http_client import (
    create_session,
    get,
)


URL = (
    "https://ravintolafactory.com/"
    "ainoa/factory-ainoa-lounas/"
)

SOURCE_URL = URL


WEEKDAYS = {
    "maanantai": "monday",
    "maanantain": "monday",
    "tiistai": "tuesday",
    "tiistain": "tuesday",
    "keskiviikko": "wednesday",
    "keskiviikon": "wednesday",
    "torstai": "thursday",
    "torstain": "thursday",
    "perjantai": "friday",
    "perjantain": "friday",
}

EXPECTED_DAYS = tuple(dict.fromkeys(WEEKDAYS.values()))


# Tavalliset päiväotsikot ja teemalounaat, esimerkiksi:
# Maanantai 7.12.2026
# Keskiviikon joululounas 9.12.2026
DAY_RE = re.compile(
    r"^[^\w]*(maanantain?|tiistain?|keskiviikko|keskiviikon|"
    r"torstain?|perjantain?)"
    r"\s+"
    r"(?:.*?\s+)?"
    r"(\d{1,2}\.\d{1,2}\.\d{4})[^\w]*$",
    re.IGNORECASE,
)


# Factory käyttää merkintöjä esimerkiksi (L+G), (VE+G+VS), (VL+VS).
DIET_GROUP_RE = re.compile(
    r"\("
    r"(?P<tags>"
    r"(?:L|VL|G|VE|M|VS)"
    r"(?:\+(?:L|VL|G|VE|M|VS))*"
    r")"
    r"\)",
    re.IGNORECASE,
)


PRICE_RE = re.compile(
    r"\bLounasbuffet\s+"
    r"(?P<price>\d+[,.]\d{2})"
    r"\s*€",
    re.IGNORECASE,
)


def normalize_line(value: str) -> str:
    """Poistaa ylimääräiset välilyönnit."""
    return re.sub(r"\s+", " ", value).strip()


def html_to_lines(html: str) -> list[str]:
    """Muuttaa HTML:n siisteiksi tekstiriveiksi."""
    soup = BeautifulSoup(html, "html.parser")
    # Päiväotsikko voi sisältää erillisiä span- tai strong-elementtejä.
    # Yhdistetään vain tunnistetut päiväotsikot, ei ruokalistarivejä.
    for heading in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        heading_text = normalize_line(heading.get_text(" ", strip=True))
        if DAY_RE.fullmatch(heading_text):
            heading.string = heading_text

    text = soup.get_text("\n", strip=True)
    lines = []

    for raw_line in text.splitlines():
        line = normalize_line(raw_line)
        if line:
            lines.append(line)

    return lines


def calculate_diet_tags(groups: list[set[str]]) -> list[str]:
    """Laskee koko annosriville pätevät ruokavaliomerkinnät.

    G = gluteeniton, VE = vegaaninen, M = maidoton,
    L = laktoositon, VL = vähälaktoosinen,
    VS = sisältää valkosipulia.
    """
    if not groups:
        return []

    if len(groups) == 1:
        preferred_order = ["VE", "M", "L", "VL", "G", "VS"]
        return [tag for tag in preferred_order if tag in groups[0]]

    result = []

    if all("VE" in group for group in groups):
        result.append("VE")
    elif all(bool(group & {"M", "VE"}) for group in groups):
        result.append("M")
    elif all(bool(group & {"L", "M", "VE"}) for group in groups):
        result.append("L")
    elif all(bool(group & {"VL", "L", "M", "VE"}) for group in groups):
        result.append("VL")

    # Gluteeniton vain, jos kaikki merkintäryhmät ovat gluteenittomia.
    if all("G" in group for group in groups):
        result.append("G")

    # Valkosipulia sisältävä, jos yksikin merkintäryhmä sisältää VS:n.
    if any("VS" in group for group in groups):
        result.append("VS")

    return result


def parse_meal(line: str) -> dict:
    """Erottaa ruokavaliomerkinnät annoksen nimestä."""
    matches = list(DIET_GROUP_RE.finditer(line))

    if not matches:
        return {"name": line, "diet": []}

    groups = []

    for match in matches:
        tags = {
            tag.strip().upper()
            for tag in match.group("tags").split("+")
        }
        groups.append(tags)

    name = normalize_line(DIET_GROUP_RE.sub("", line))

    return {
        "name": name,
        "diet": calculate_diet_tags(groups),
    }


def parse_price(lines: list[str]) -> list[dict]:
    """Etsii varsinaisen lounasbuffetin hinnan."""
    for line in lines:
        match = PRICE_RE.search(line)
        if not match:
            continue

        price = match.group("price").replace(".", ",")
        return [{"label": "Lounasbuffet", "price": f"{price} €"}]

    return []


def parse_menu(lines: list[str]) -> dict:
    """Parsii suomenkielisen maanantai-perjantai-listan."""
    start_index = None

    for index, line in enumerate(lines):
        match = DAY_RE.match(line)
        if not match:
            continue

        # Tunnistetaan myös maanantain teemalounaat.
        if WEEKDAYS[match.group(1).lower()] == "monday":
            start_index = index
            break

    if start_index is None:
        raise ValueError(
            "Factory Ainoa: Monday lunch heading was not found"
        )

    days = {}
    dates = {}
    current_day = None

    for line in lines[start_index:]:
        # Suomenkielisen listan jälkeen alkaa englanninkielinen versio.
        if re.match(r"^Monday\s+\d", line, re.IGNORECASE):
            break

        if line.lower().startswith("henkilökuntamme auttaa"):
            break

        day_match = DAY_RE.match(line)
        if day_match:
            finnish_day = day_match.group(1).lower()
            current_day = WEEKDAYS[finnish_day]
            date_string = day_match.group(2)

            days[current_day] = []
            dates[current_day] = date_string
            continue

        if current_day is None:
            continue

        days[current_day].append(parse_meal(line))

    # Vajaata viikkolistaa ei hyväksytä onnistuneeksi hauksi.
    missing_days = [day for day in EXPECTED_DAYS if day not in days]
    if missing_days:
        raise ValueError(
            "Factory Ainoa: missing weekdays: " + ", ".join(missing_days)
        )

    # Tyhjää päivää ei hyväksytä. Jos ravintola on suljettu,
    # lähteessä pitää olla tunnistettu päiväotsikko ja sulkemistieto.
    empty_days = [day for day in EXPECTED_DAYS if not days[day]]
    if empty_days:
        raise ValueError(
            "Factory Ainoa: no meals or closure information for: "
            + ", ".join(empty_days)
        )

    return {"days": days, "dates": dates}


def create_week_label(dates: dict) -> str | None:
    """Luo esimerkiksi VIIKKO 50 | 7.-11.12.2026."""
    if not dates:
        return None

    parsed_dates = []
    for value in dates.values():
        try:
            parsed_dates.append(datetime.strptime(value, "%d.%m.%Y"))
        except ValueError:
            continue

    if not parsed_dates:
        return None

    parsed_dates.sort()
    first = parsed_dates[0]
    last = parsed_dates[-1]
    week_number = first.isocalendar().week

    if first.month == last.month and first.year == last.year:
        date_range = f"{first.day}.-{last.day}.{last.month}.{last.year}"
    else:
        date_range = (
            f"{first.day}.{first.month}.{first.year} - "
            f"{last.day}.{last.month}.{last.year}"
        )

    return f"VIIKKO {week_number} | {date_range}"


def fetch() -> dict:
    """Main scraperin kutsuma julkinen funktio."""
    session = create_session()
    print("  Fetching Factory Ainoa HTML page...")

    response = get(
        session,
        URL,
        headers={"Accept": "text/html,application/xhtml+xml"},
    )

    lines = html_to_lines(response.text)
    menu = parse_menu(lines)
    prices = parse_price(lines)
    week = create_week_label(menu["dates"])

    print("  Factory Ainoa HTML parsing succeeded")

    return {
        "name": "Factory Ainoa",
        "address": "Länsituuli 5, 02100 Espoo",
        "source": SOURCE_URL,
        "week": week,
        "source_updated": response.headers.get("Last-Modified"),
        "prices": prices,
        "day_info": {
            key: {"date": datetime.strptime(value, "%d.%m.%Y").date().isoformat()}
            for key, value in menu["dates"].items()
        },
        "days": menu["days"],
    }


if __name__ == "__main__":
    import json

    result = fetch()
    print()
    print(json.dumps(result, ensure_ascii=False, indent=2))

