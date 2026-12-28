from __future__ import annotations

import importlib
import json
import pkgutil
import time
from datetime import datetime
from pathlib import Path

import scrapers
from common.menu_validation import (
    TIMEZONE, WEEKDAY_KEYS, MenuUnavailableError, UnverifiedMenuError,
    validate_menu_week,
)
from common.restaurant_metadata import get_restaurant_metadata

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_FILE = BASE_DIR / "site" / "data" / "lunch.json"
MAX_ATTEMPTS = 3
RETRY_DELAYS = [15, 45]

RESTAURANT_ORDER = [
    "Tapiolan Keilahalli",
    "Factory Ainoa",
]


def validate_restaurant(restaurant: dict, today=None) -> None:
    if not isinstance(restaurant, dict):
        raise TypeError("Scraper must return a dict")

    if not restaurant.get("name"):
        raise ValueError("Restaurant name is missing")

    days = restaurant.get("days")
    if not isinstance(days, dict) or not days:
        raise ValueError("Lunch days are missing")

    if any(key not in WEEKDAY_KEYS for key in days):
        raise ValueError("Invalid weekday key")

    if any(not isinstance(meals, list) for meals in days.values()):
        raise ValueError("Invalid meal list")

    meal_count = sum(len(meals) for meals in days.values())
    if not meal_count:
        raise ValueError("No meals found")

    menu_type = restaurant.get("menu_type", "weekly")
    if menu_type not in {"weekly", "alternating", "recurring"}:
        raise ValueError(f"Unknown menu type: {menu_type!r}")

    checked_at = datetime.now(TIMEZONE)
    restaurant["menu_type"] = menu_type
    restaurant["menu_week_start"] = validate_menu_week(
        restaurant,
        today or checked_at.date(),
        allow_undated=(menu_type == "recurring"),
    )
    restaurant["menu_checked_at"] = checked_at.isoformat(timespec="seconds")
    restaurant["status"] = "available"

    if restaurant["menu_week_start"] is None:
        print(f"  Validation OK: {meal_count} meals, recurring undated menu")
    else:
        print(
            f"  Validation OK: {meal_count} meals, "
            f"week starting {restaurant['menu_week_start']}"
        )


def fetch_with_retry(module_name, fetch_function, today=None, metadata=None):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            print(f"  Attempt {attempt}/{MAX_ATTEMPTS}: {module_name}")
            result = fetch_function()
            if not isinstance(result, dict):
                raise TypeError("Scraper must return a dict")

            # Listatyyppi on tiedettävä ennen validointia.
            restaurant = {
                **get_restaurant_metadata(module_name),
                **(metadata or {}),
                **result,
            }

            validate_restaurant(restaurant, today)
            return restaurant

        except Exception as exc:
            print(
                f"  WARNING: Attempt {attempt}/{MAX_ATTEMPTS} failed: "
                f"{type(exc).__name__}: {exc}"
            )
            # Päivämäärättömän listan hakeminen minuutin sisällä uudestaan
            # ei yleensä ratkaise sitä, ettei lähde ilmoita voimassaoloa.
            if isinstance(exc, UnverifiedMenuError) or attempt == MAX_ATTEMPTS:
                raise
            delay = RETRY_DELAYS[attempt - 1]
            print(f"  Retrying in {delay} seconds...")
            time.sleep(delay)


def discover_scrapers():
    found = []
    failed_imports = []

    for module_info in sorted(
        pkgutil.iter_modules(scrapers.__path__), key=lambda module: module.name
    ):
        module_name = module_info.name
        if module_name.startswith("_"):
            continue

        try:
            module = importlib.import_module(f"scrapers.{module_name}")
        except Exception as exc:
            failed_imports.append((module_name, f"Import failed: {exc}"))
            print(f"ERROR importing {module_name}: {exc}")
            continue

        fetch_function = getattr(module, "fetch", None)
        if not callable(fetch_function):
            print(f"Skipping {module_name}: no callable fetch() function")
            continue

        found.append((
            module_name,
            fetch_function,
            get_restaurant_metadata(module_name, module),
        ))

    return found, failed_imports


def unavailable_restaurant(module_name, metadata=None, status="unavailable"):
    """Palauta ravintolakortti, mutta älä julkaise vanhoja ruokia tai hintoja."""
    return {
        **get_restaurant_metadata(module_name),
        **(metadata or {}),
        "status": status,
        "menu_week_start": None,
        "menu_checked_at": None,
        "week": None,
        "prices": [],
        "day_info": {},
        "days": {},
    }


def sort_restaurants(restaurants: list[dict]) -> None:
    order = {name: index for index, name in enumerate(RESTAURANT_ORDER)}
    restaurants.sort(key=lambda restaurant: (
        order.get(restaurant["name"], len(RESTAURANT_ORDER)),
        restaurant["name"].casefold(),
    ))


def main():
    restaurants = []
    failed = []
    started = datetime.now(TIMEZONE)
    today = started.date()

    scraper_modules, import_errors = discover_scrapers()
    failed.extend(import_errors)

    print(f"Found {len(scraper_modules)} scraper(s)")

    for module_name, error in import_errors:
        restaurants.append(unavailable_restaurant(module_name))

    for module_name, fetch_function, metadata in scraper_modules:
        print(f"Running {module_name}...")
        try:
            restaurant = fetch_with_retry(
                module_name, fetch_function, today, metadata
            )
            restaurants.append(restaurant)
            print(f"OK: {restaurant['name']}")

        except Exception as exc:
            failed.append((module_name, str(exc)))
            status = (
                exc.status if isinstance(exc, MenuUnavailableError)
                else "unavailable"
            )
            restaurants.append(
                unavailable_restaurant(module_name, metadata, status)
            )
            print(f"ERROR: {module_name}: {exc}")

        print()

    if not restaurants:
        raise RuntimeError("No restaurant scrapers discovered.")

    # Jos ajo sattuu ylittämään viikonvaihteen, vanhaa dataa ei julkaista.
    finished = datetime.now(TIMEZONE)
    if finished.date().isocalendar()[:2] != today.isocalendar()[:2]:
        raise RuntimeError("ISO week changed during scraping; rerun the workflow.")

    sort_restaurants(restaurants)
    successful = sum(r["status"] == "available" for r in restaurants)

    data = {
        "generated_at": finished.isoformat(timespec="seconds"),
        "timezone": "Europe/Helsinki",
        "summary": {
            "available": successful,
            "unavailable": len(restaurants) - successful,
        },
        "restaurants": restaurants,
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_file = OUTPUT_FILE.with_suffix(".json.tmp")
    with temp_file.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    temp_file.replace(OUTPUT_FILE)

    print(f"Wrote {OUTPUT_FILE}")
    print(f"Successful restaurants: {successful}")
    print(f"Unavailable restaurants: {len(restaurants) - successful}")

    if failed:
        print(f"Failed scrapers: {len(failed)}")
        for name, error in failed:
            print(f"  - {name}: {error}")

    # Myös täysin epäonnistunut ajo julkaisee tyhjät ravintolakortit.
    # Vanha julkaisu ei silloin jää vahingossa voimassaolevaksi.
    if successful == 0:
        print("::warning::No current menus available; publishing unavailable cards.")
    elif failed:
        print(f"::warning::{len(failed)} restaurant menu(s) unavailable.")


if __name__ == "__main__":
    main()

