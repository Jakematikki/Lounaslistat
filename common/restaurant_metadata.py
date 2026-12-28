"""Perustiedot myös tilanteisiin, joissa scraper ei pysty latautumaan."""

RESTAURANTS = {
    "tapiolan_keilahalli": {
        "name": "Tapiolan Keilahalli",
        "address": "Kauppamiehentie 6, 02100 Espoo",
        "source": "https://tapiolankeilahalli.fi/keittio/#lounas",
    },
    "factory_ainoa": {
        "name": "Factory Ainoa",
        "address": "Länsituuli 5, 02100 Espoo",
        "source": "https://ravintolafactory.com/ainoa/factory-ainoa-lounas/",
    },
    "beef_and_grill": {
        "name": "Beef & Grill",
        "menu_type": "recurring",
        "address": "Länsituuli 10, 02100 Espoo",
        "source": "https://beefandgrill.fi/#lunch",
    },
    "delhi_rasoi": {
        "name": "Delhi Rasoi Tapiola",
        "address": "Länsituuli 5, 02100 Espoo",
        "source": "https://delhirasoi.fi/lunch?store=8",
    },
    "street_canteen": {
        "name": "Street Canteen Ainoa",
        "menu_type": "alternating",
        "address": "Länsituuli 2, 02100 Espoo",
        "source": "https://www.streetcanteen.fi/menu-1",
    },
}


def get_restaurant_metadata(module_name: str, module=None) -> dict:
    # Uudet scraperit löytyvät automaattisesti. Ne voivat ilmoittaa
    # perustietonsa myös omassa RESTAURANT_INFO-sanakirjassaan.
    metadata = {
        "name": module_name.replace("_", " ").title(),
        "menu_type": "weekly",
        **RESTAURANTS.get(module_name, {}),
    }
    custom = getattr(module, "RESTAURANT_INFO", None)
    if isinstance(custom, dict):
        metadata.update({
            key: value for key, value in custom.items()
            if key in {"name", "address", "source", "menu_type"} and value
        })
    return metadata

