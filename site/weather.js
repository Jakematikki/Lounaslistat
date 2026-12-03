const LUNCH_HOURS = [11, 12, 13, 14];

const WEATHER_REFRESH_INTERVAL = 15 * 60 * 1000;

const WEATHER_URL =
    "https://api.open-meteo.com/v1/forecast?" +
    new URLSearchParams({
        latitude: "60.176",
        longitude: "24.805",
        hourly: [
            "temperature_2m",
            "weather_code",
            "precipitation_probability",
            "wind_speed_10m",
            "wind_direction_10m"
        ].join(","),
        wind_speed_unit: "ms",
        timezone: "Europe/Helsinki",
        forecast_days: "1"
    });


function getWeatherCondition(code) {

    if (code === 0)
        return ["☀️", "Selkeää"];

    if (code === 1)
        return ["🌤️", "Melko selkeää"];

    if (code === 2)
        return ["⛅", "Puolipilvistä"];

    if (code === 3)
        return ["☁️", "Pilvistä"];

    if ([45, 48].includes(code))
        return ["🌫️", "Sumua"];

    if ([51, 53, 55].includes(code))
        return ["🌦️", "Tihkusadetta"];

    if ([56, 57, 66, 67].includes(code))
        return ["🌧️", "Jäätävää sadetta"];

    if ([61, 63, 65].includes(code))
        return ["🌧️", "Vesisadetta"];

    if ([71, 73, 75, 77].includes(code))
        return ["🌨️", "Lumisadetta"];

    if ([80, 81, 82].includes(code))
        return ["🌦️", "Sadekuuroja"];

    if ([85, 86].includes(code))
        return ["🌨️", "Lumikuuroja"];

    if ([95, 96, 99].includes(code))
        return ["⛈️", "Ukkosta"];

    return ["🌡️", "Tuntematon säätila"];
}


function getWindDirection(degrees) {

    if (!Number.isFinite(degrees))
        return "–";

    const arrows = [
        "↓", "↙", "←", "↖",
        "↑", "↗", "→", "↘"
    ];

    return arrows[
        Math.round(degrees / 45) % 8
    ];
}


function createWeatherHour(
    hour,
    temperature,
    code,
    rain,
    windSpeed,
    windDirection
) {

    const [icon, description] =
        getWeatherCondition(code);

    const windArrow =
        getWindDirection(windDirection);

    const element =
        document.createElement("div");

    element.className = "weather-hour";

    element.innerHTML = `
        <div class="weather-time">
            ${hour}:00
        </div>

        <div class="weather-icon"
             role="img"
             aria-label="${description}"
             title="${description}">
            ${icon}
        </div>

        <div class="weather-temperature">
            ${Number.isFinite(temperature)
                ? Math.round(temperature) + "°"
                : "–"}
        </div>

        <div class="weather-rain"
             title="Sateen todennäköisyys">
            💧 ${Number.isFinite(rain)
                ? rain + " %"
                : "–"}
        </div>

        <div class="weather-wind"
             title="Tuulen kulkusuunta ja nopeus">
            ${windArrow}
            ${Number.isFinite(windSpeed)
                ? Math.round(windSpeed) + " m/s"
                : "–"}
        </div>
    `;

    return element;
}


function getWeatherDate() {

    const parts = new Intl.DateTimeFormat("fi-FI", {
        timeZone: "Europe/Helsinki",
        year: "numeric",
        month: "2-digit",
        day: "2-digit"
    }).formatToParts(new Date());

    const getPart = type =>
        parts.find(part => part.type === type).value;

    return [
        getPart("year"),
        getPart("month"),
        getPart("day")
    ].join("-");
}


async function loadLunchWeather() {

    const widget =
        document.getElementById("weather");

    const forecast =
        document.getElementById("weather-forecast");

    if (!widget || !forecast)
        return;

    try {

        const response = await fetch(WEATHER_URL, {
            cache: "no-store",
            signal: AbortSignal.timeout(10000)
        });

        if (!response.ok) {
            throw new Error(
                `Weather API: HTTP ${response.status}`
            );
        }

        const data = await response.json();

        const hourly = data.hourly;

        if (!hourly || !Array.isArray(hourly.time)) {
            throw new Error(
                "Missing hourly weather data"
            );
        }

        const date = getWeatherDate();
        const elements = [];

        for (const hour of LUNCH_HOURS) {

            const time =
                String(hour).padStart(2, "0");

            const index = hourly.time.findIndex(
                value =>
                    value === `${date}T${time}:00`
            );

            if (index === -1)
                continue;

            elements.push(
                createWeatherHour(
                    hour,
                    hourly.temperature_2m?.[index],
                    hourly.weather_code?.[index],
                    hourly.precipitation_probability?.[index],
                    hourly.wind_speed_10m?.[index],
                    hourly.wind_direction_10m?.[index]
                )
            );
        }

        if (elements.length !== LUNCH_HOURS.length) {
            throw new Error(
                "Incomplete lunch weather forecast"
            );
        }

        forecast.replaceChildren(...elements);

        widget.dataset.forecastDate = date;

        widget.hidden = false;

        widget.classList.remove("weather-stale");

    } catch (error) {

        console.warn(
            "Lunch weather loading failed:",
            error
        );

        // Säilytetään aikaisempi ennuste vain,
        // jos se koskee edelleen kuluvaa päivää.

        if (
            forecast.childElementCount > 0 &&
            widget.dataset.forecastDate === getWeatherDate()
        ) {

            widget.classList.add("weather-stale");

        } else {

            widget.hidden = true;
        }
    }
}


document.addEventListener("DOMContentLoaded", () => {

    loadLunchWeather();

    setInterval(
        loadLunchWeather,
        WEATHER_REFRESH_INTERVAL
    );

});
