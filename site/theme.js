function getSeasonalTheme() {
    const month = Number(
        new Intl.DateTimeFormat("fi-FI", {
            month: "numeric",
            timeZone: "Europe/Helsinki"
        }).format(new Date())
    );

    if (month === 12) {
        return "christmas";
    }

    if (month <= 2) {
        return "winter";
    }

    if (month <= 5) {
        return "spring";
    }

    if (month <= 8) {
        return "summer";
    }

    return "autumn";
}

const availableThemes = [
    "default",
    "christmas",
    "winter",
    "spring",
    "summer",
    "autumn"
];

const params = new URLSearchParams(location.search);
const requestedTheme = params.get("theme");

document.documentElement.dataset.theme =
    availableThemes.includes(requestedTheme)
        ? requestedTheme
        : getSeasonalTheme();
