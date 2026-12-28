from __future__ import annotations

import importlib
import json
import pkgutil
import time
import re

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import scrapers


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_FILE = BASE_DIR / "site" / "data" / "lunch.json"
MAX_ATTEMPTS = 3
RETRY_DELAYS = [15, 45]

#
# Ravintoloiden näyttöjärjestys.
#
# Listalla olevat ravintolat tulevat tässä järjestyksessä.
# Muut ravintolat tulevat näiden jälkeen aakkosjärjestyksessä.
#
RESTAURANT_ORDER = [
    "Tapiolan Keilahalli",
    "Factory Ainoa",
]
def validate_menu_week(restaurant: dict) -> None:

    current_week = datetime.now(
        ZoneInfo("Europe/Helsinki")
    ).isocalendar().week

    week_label = restaurant.get("week") or ""

    match = re.search(
        r"\bVIIKKO\s+(\d{1,2})\b",
        week_label,
        re.IGNORECASE
    )

    if not match:
        raise ValueError(
            f"Cannot determine menu week: {week_label}"
        )

    menu_week = int(match.group(1))

    if menu_week != current_week:
        raise ValueError(
            f"Menu is not valid for current week: "
            f"menu week={menu_week}, "
            f"current week={current_week}"
        )

    print(f"  Menu week validation OK: {menu_week}")
def validate_restaurant(restaurant: dict) -> None:

    if not isinstance(restaurant, dict):
        raise TypeError("Scraper must return a dict")

    if not restaurant.get("name"):
        raise ValueError("Restaurant name is missing")

    days = restaurant.get("days")

    if not isinstance(days, dict) or not days:
        raise ValueError("Lunch days are missing")

    if any(
        not isinstance(meals, list)
        for meals in days.values()
    ):
        raise ValueError("Invalid meal list")

    meal_count = sum(
        len(meals)
        for meals in days.values()
    )

    if meal_count == 0:
        raise ValueError("No meals found")

    print(f"  Validation OK: {meal_count} meals")
    validate_menu_week(restaurant)

    print(f"  Validation OK: {meal_count} meals")





def fetch_with_retry(module_name, fetch_function):

    for attempt in range(1, MAX_ATTEMPTS + 1):

        try:
            print(
                f"  Attempt {attempt}/{MAX_ATTEMPTS}: "
                f"{module_name}"
            )

            restaurant = fetch_function()

            validate_restaurant(restaurant)

            return restaurant

        except Exception as exc:

            print(
                f"  WARNING: Attempt "
                f"{attempt}/{MAX_ATTEMPTS} failed: "
                f"{type(exc).__name__}: {exc}"
            )

            if attempt == MAX_ATTEMPTS:
                raise

            delay = RETRY_DELAYS[attempt - 1]

            print(f"  Retrying in {delay} seconds...")

            time.sleep(delay)
            
def discover_scrapers():
    found = []
    failed_imports = []

    modules = sorted(
        pkgutil.iter_modules(scrapers.__path__),
        key=lambda module: module.name
    )

    for module_info in modules:
        module_name = module_info.name

        if module_name.startswith("_"):
            continue

        full_module_name = f"scrapers.{module_name}"

        try:
            module = importlib.import_module(full_module_name)
        except Exception as exc:
            failed_imports.append(
                (
                    module_name,
                    f"Import failed: {exc}"
                )
            )

            print(
                f"ERROR importing {module_name}: {exc}"
            )

            continue

        fetch_function = getattr(
            module,
            "fetch",
            None
        )

        if not callable(fetch_function):
            print(
                f"Skipping {module_name}: "
                "no callable fetch() function"
            )

            continue

        found.append(
            (
                module_name,
                fetch_function
            )
        )

    return found, failed_imports


def sort_restaurants(
    restaurants: list[dict]
) -> None:
    """
    Järjestää ravintolat RESTAURANT_ORDER-listan mukaan.

    Listalta puuttuvat ravintolat tulevat lopuksi
    aakkosjärjestyksessä.
    """

    order = {
        name: index
        for index, name
        in enumerate(
            RESTAURANT_ORDER
        )
    }

    restaurants.sort(
        key=lambda restaurant: (
            order.get(
                restaurant["name"],
                len(RESTAURANT_ORDER)
            ),
            restaurant["name"].casefold(),
        )
    )


def main():
    restaurants = []
    failed = []

    scraper_modules, import_errors = (
        discover_scrapers()
    )

    failed.extend(
        import_errors
    )

    print(
        f"Found {len(scraper_modules)} "
        "scraper(s)"
    )

    print()

    for module_name, fetch_function in scraper_modules:
        try:
            print(
                f"Running {module_name}..."
            )
            restaurant = fetch_with_retry(
                module_name,
                fetch_function
            )

            if not isinstance(
                restaurant,
                dict
            ):
                raise TypeError(
                    "Scraper fetch() must return a dict"
                )

            if not restaurant.get(
                "name"
            ):
                raise ValueError(
                    "Scraper result does not contain "
                    "restaurant name"
                )

            restaurants.append(
                restaurant
            )

            print(
                f"OK: {restaurant['name']}"
            )

        except Exception as exc:
            failed.append(
                (
                    module_name,
                    str(exc)
                )
            )

            print(
                f"ERROR: {module_name}: {exc}"
            )

        print()

    if not restaurants:
        raise RuntimeError(
            "All restaurant scrapers failed; "
            "lunch.json was not updated."
        )

    #
    # Järjestetään ravintolat ennen JSON:n kirjoittamista.
    #
    sort_restaurants(
        restaurants
    )

    data = {
        "generated_at": datetime.now(
            ZoneInfo("Europe/Helsinki")
        ).isoformat(
            timespec="seconds"
        ),
        "timezone": "Europe/Helsinki",
        "restaurants": restaurants,
    }

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2
        )

    print(
        f"Wrote {OUTPUT_FILE}"
    )

    print(
        f"Successful restaurants: "
        f"{len(restaurants)}"
    )

    print()
    print("Restaurant order:")

    for index, restaurant in enumerate(
        restaurants,
        start=1
    ):
        print(
            f"  {index}. "
            f"{restaurant['name']}"
        )

    if failed:
        print()

        print(
            f"Failed scrapers: "
            f"{len(failed)}"
        )

        for name, error in failed:
            print(
                f"  - {name}: {error}"
            )


if __name__ == "__main__":
    main()
