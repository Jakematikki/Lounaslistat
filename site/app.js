const DAY_NAMES = {
    monday: "Maanantai",
    tuesday: "Tiistai",
    wednesday: "Keskiviikko",
    thursday: "Torstai",
    friday: "Perjantai",
    saturday: "Lauantai",
    sunday: "Sunnuntai",
};

const JS_DAY_TO_KEY = [
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
];

const WEEKDAY_KEYS = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
];

const TIMEZONE = "Europe/Helsinki";


/*
 * Päivämäärän käsittely Suomen aikavyöhykkeellä.
 */

function getHelsinkiDate(value) {
    if (!value) {
        return null;
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return null;
    }

    const parts = new Intl.DateTimeFormat("en-CA", {
        timeZone: TIMEZONE,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
    }).formatToParts(date);

    const fields = Object.fromEntries(
        parts.map(({ type, value }) => [type, value])
    );

    return new Date(Date.UTC(
        Number(fields.year),
        Number(fields.month) - 1,
        Number(fields.day)
    ));
}


/*
 * ISO-viikkonumero ja viikkovuosi.
 */

function getIsoWeek(date) {
    if (!date) {
        return null;
    }

    const thursday = new Date(date.getTime());

    thursday.setUTCDate(
        thursday.getUTCDate() +
        4 -
        (thursday.getUTCDay() || 7)
    );

    const year = thursday.getUTCFullYear();

    const firstDay = new Date(Date.UTC(year, 0, 1));

    const week = Math.ceil(
        ((thursday - firstDay) / 86400000 + 1) / 7
    );

    return {
        year,
        week,
    };
}


function sameWeek(first, second) {
    return Boolean(
        first &&
        second &&
        first.year === second.year &&
        first.week === second.week
    );
}


/*
 * Valitun viikonpäivän päivämäärä
 * nykyisellä viikolla.
 */

function getDateForWeekday(today, dayKey) {
    const dayIndex = WEEKDAY_KEYS.indexOf(dayKey);

    const result = new Date(today.getTime());

    const mondayOffset =
        (result.getUTCDay() + 6) % 7;

    result.setUTCDate(
        result.getUTCDate() -
        mondayOffset +
        dayIndex
    );

    return result.toISOString().slice(0, 10);
}


/*
 * Tarkistetaan ravintolan ruokalistan
 * voimassaolo.
 */

function isMenuCurrent(
    restaurant,
    currentWeek,
    selectedDay,
    today
) {
    if (restaurant.status !== "available") {
        return false;
    }

    const menuType = restaurant.menu_type ?? "weekly";

    if (!["weekly", "alternating", "recurring"].includes(menuType)) {
        return false;
    }

    const monday = getDateForWeekday(today, "monday");

    // Toistuvan listan on oltava haettu tämän viikon aikana.
    // Tarkistusaika ei tarkoita lähteen ilmoittamaa voimassaoloaikaa.
    if (menuType === "recurring") {
        const checkedDate = getHelsinkiDate(
            restaurant.menu_checked_at
        );

        if (
            !sameWeek(getIsoWeek(checkedDate), currentWeek) ||
            checkedDate > today
        ) {
            return false;
        }
    }

    const undatedRecurring =
        menuType === "recurring" &&
        restaurant.menu_week_start === null;

    // Päivätyt ja vuorottelevat listat tarvitsevat validoidun viikon.
    if (!undatedRecurring &&
        restaurant.menu_week_start !== monday) {
        return false;
    }

    const weekLabel = String(restaurant.week ?? "");

    const match = weekLabel.match(
        /\bVIIKKO\s+(\d{1,2})\b/i
    );

    // Päiväämättömän toistuvan listan ei tarvitse ilmoittaa viikkoa.
    // Jos viikko on ilmoitettu, sen on edelleen täsmättävä.
    if (!match && (menuType !== "recurring" || weekLabel.trim())) {
        return false;
    }

    if (match && Number(match[1]) !== currentWeek.week) {
        console.warn(
            `${restaurant.name}: ` +
            `Menu week ${match[1]}, ` +
            `current week ${currentWeek.week}`
        );
        return false;
    }

    /*
     * Tarkistetaan myös tarkka päivämäärä,
     * jos scraper on palauttanut sen.
     */

    const menuDate =
        restaurant.day_info?.[selectedDay]?.date;

    const expectedDate = getDateForWeekday(
        today,
        selectedDay
    );

    if (menuDate && menuDate !== expectedDate) {
        console.warn(
            `${restaurant.name}: ` +
            `Menu date ${menuDate}, ` +
            `expected ${expectedDate}`
        );

        return false;
    }

    return true;
}


/*
 * Valitaan näytettävä viikonpäivä.
 *
 * Testaus esimerkiksi:
 * ?day=monday
 */

function getSelectedDay(today) {
    const params = new URLSearchParams(
        window.location.search
    );

    const requestedDay = params
        .get("day")
        ?.toLowerCase();

    if (
        requestedDay &&
        Object.hasOwn(DAY_NAMES, requestedDay)
    ) {
        return requestedDay;
    }

    return JS_DAY_TO_KEY[today.getUTCDay()];
}


function formatGeneratedAt(value) {
    if (!value) {
        return "";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "";
    }

    return new Intl.DateTimeFormat("fi-FI", {
        timeZone: TIMEZONE,
        dateStyle: "short",
        timeStyle: "short",
    }).format(date);
}


function createElement(tag, className, text) {
    const element = document.createElement(tag);

    if (className) {
        element.className = className;
    }

    if (text !== undefined && text !== null) {
        element.textContent = text;
    }

    return element;
}


/*
 * Ravintolakortin muodostaminen.
 */

function createRestaurantCard(
    restaurant,
    selectedDay,
    menuIsCurrent,
    currentWeek
) {

    const card = createElement(
        "article",
        "restaurant-card"
    );


    /*
     * Ravintolan otsikko.
     */

    const header = createElement(
        "div",
        "restaurant-card-header"
    );

    header.appendChild(
        createElement(
            "h2",
            null,
            restaurant.name
        )
    );


    /*
     * Ravintolan metatiedot.
     */

    const meta = createElement(
        "div",
        "restaurant-meta"
    );

    meta.appendChild(
        createElement(
            "span",
            "restaurant-date",
            DAY_NAMES[selectedDay] ?? selectedDay
        )
    );

    const isRecurring =
        restaurant.menu_type === "recurring";

    let weekLabel;

    if (isRecurring && (!menuIsCurrent || !restaurant.menu_week_start)) {

        weekLabel = "Toistuva lounaslista";

        if (menuIsCurrent) {
            const checked = new Date(restaurant.menu_checked_at);

            if (!Number.isNaN(checked.getTime())) {
                const checkedDate = new Intl.DateTimeFormat("fi-FI", {
                    timeZone: TIMEZONE,
                    dateStyle: "short",
                }).format(checked);

                weekLabel += ` · Tarkistettu ${checkedDate}`;
            }
        }

    } else {

        weekLabel =
            menuIsCurrent && restaurant.week
                ? restaurant.week
                : `VIIKKO ${currentWeek.week}`;
    }

    meta.appendChild(
        createElement(
            "span",
            null,
            weekLabel
        )
    );

    if (restaurant.address) {
        meta.appendChild(
            createElement(
                "span",
                null,
                restaurant.address
            )
        );
    }

    header.appendChild(meta);
    card.appendChild(header);


    /*
     * Hinnat näytetään vain, jos
     * ruokalista on voimassa.
     */

    if (
        menuIsCurrent &&
        Array.isArray(restaurant.prices) &&
        restaurant.prices.length > 0
    ) {

        const prices = createElement(
            "div",
            "restaurant-prices"
        );

        for (const price of restaurant.prices) {

            const priceText = [
                price.label,
                price.price
            ]
                .filter(Boolean)
                .join(" ");

            prices.appendChild(
                createElement(
                    "span",
                    "restaurant-price",
                    priceText
                )
            );
        }

        card.appendChild(prices);
    }


    /*
     * Valitaan päivän ruokalista.
     * Vanhentuneita ruokia ei hyväksytä.
     */

    const meals =
        menuIsCurrent &&
        Array.isArray(restaurant.days?.[selectedDay])
            ? restaurant.days[selectedDay]
            : [];


    /*
     * Vanhentunut ruokalista.
     */

    if (!menuIsCurrent) {

        card.classList.add("menu-unavailable");

        card.appendChild(
            createElement(
                "div",
                "meal",
                restaurant.status === "unverified"
                    ? "Lounaslistan voimassaoloa ei voitu vahvistaa."
                    : restaurant.status === "stale"
                        ? "Tämän viikon lounaslistaa ei ole saatavilla."
                        : "Tämän viikon lounaslistaa ei voitu hakea."
            )
        );

    } else if (meals.length === 0) {

        /*
         * Voimassa oleva lista,
         * mutta valitulle päivälle ei ole ruokia.
         */

        card.appendChild(
            createElement(
                "div",
                "meal",
                "Ei lounaslistaa tälle päivälle."
            )
        );

    } else {

        const list = createElement(
            "ul",
            "meal-list"
        );

        for (const meal of meals) {

            const item = createElement(
                "li",
                "meal"
            );


            /*
             * Annoksen nimi ja mahdollinen hinta.
             */

            const mealHeading = createElement(
                "div",
                "meal-heading"
            );

            mealHeading.appendChild(
                createElement(
                    "div",
                    "meal-name",
                    meal.name
                )
            );

            if (meal.price) {
                mealHeading.appendChild(
                    createElement(
                        "span",
                        "meal-price",
                        meal.price
                    )
                );
            }

            item.appendChild(mealHeading);


            /*
             * Annoksen kuvaus.
             */

            if (meal.description) {
                item.appendChild(
                    createElement(
                        "div",
                        "meal-description",
                        meal.description
                    )
                );
            }


            /*
             * Ruokavaliomerkinnät.
             */

            if (
                Array.isArray(meal.diet) &&
                meal.diet.length > 0
            ) {

                const details = createElement(
                    "div",
                    "meal-details"
                );

                const diet = createElement(
                    "div",
                    "diet"
                );

                for (const tag of meal.diet) {

                    diet.appendChild(
                        createElement(
                            "span",
                            "diet-tag",
                            tag
                        )
                    );
                }

                details.appendChild(diet);
                item.appendChild(details);
            }

            list.appendChild(item);
        }

        card.appendChild(list);
    }


    /*
     * Linkki alkuperäiseen ruokalistaan
     * säilytetään myös vanhentuneilla listoilla.
     */

    if (restaurant.source) {

        const footer = createElement(
            "div",
            "restaurant-footer"
        );

        const link = createElement(
            "a",
            "restaurant-source",
            "Avaa ravintolan alkuperäinen lounaslista"
        );

        link.href = restaurant.source;
        link.target = "_blank";
        link.rel = "noopener noreferrer";

        footer.appendChild(link);
        card.appendChild(footer);
    }

    return card;
}


/*
 * Ladataan lounaslistat.
 */

async function loadLunchMenus() {

    const root = document.getElementById(
        "restaurants"
    );

    const updated = document.getElementById(
        "updated"
    );

    if (!root) {
        console.error(
            'Element with id="restaurants" was not found.'
        );

        return;
    }


    /*
     * Nykyinen päivämäärä ja viikko Suomessa.
     */

    const today = getHelsinkiDate(new Date());

    const currentWeek = getIsoWeek(today);

    const selectedDay = getSelectedDay(today);


    try {

        const response = await fetch(
            "./data/lunch.json",
            {
                cache: "no-store"
            }
        );

        if (!response.ok) {
            throw new Error(
                `lunch.json returned HTTP ${response.status}`
            );
        }

        const data = await response.json();


        /*
         * Tarkistetaan koko JSON-tiedoston
         * päivitysviikko.
         */

        const generatedDate = getHelsinkiDate(
            data.generated_at
        );

        const generatedWeek = getIsoWeek(
            generatedDate
        );

        const dataIsCurrent = sameWeek(
            generatedWeek,
            currentWeek
        );

        if (!dataIsCurrent) {
            console.warn(
                "Lunch data has not been updated " +
                "during the current week."
            );
        }


        /*
         * Sivuston päivitysaika.
         */

        if (updated) {

            const generated = formatGeneratedAt(
                data.generated_at
            );

            const dayName =
                DAY_NAMES[selectedDay] ??
                selectedDay;

            if (!dataIsCurrent) {

                updated.textContent = generated
                    ? `${dayName} · Viimeisin päivitys ${generated} · Tämän viikon päivitys puuttuu`
                    : `${dayName} · Tämän viikon päivitys puuttuu`;

            } else if (data.summary?.available === 0) {

                updated.textContent =
                    `${dayName} · Lounaslistojen päivitys ei onnistunut`;

            } else {

                updated.textContent = generated
                    ? `${dayName} · Päivitetty ${generated}`
                    : dayName;
            }
        }


        root.replaceChildren();


        /*
         * Tarkistetaan ravintolalista.
         */

        if (
            !Array.isArray(data.restaurants) ||
            data.restaurants.length === 0
        ) {

            root.appendChild(
                createElement(
                    "div",
                    "message",
                    "Lounaslistoja ei löytynyt."
                )
            );

            return;
        }


        /*
         * Jokaisen ravintolan voimassaolo
         * tarkistetaan erikseen.
         */

        for (const restaurant of data.restaurants) {

            const menuIsCurrent =
                dataIsCurrent &&
                isMenuCurrent(
                    restaurant,
                    currentWeek,
                    selectedDay,
                    today
                );

            root.appendChild(
                createRestaurantCard(
                    restaurant,
                    selectedDay,
                    menuIsCurrent,
                    currentWeek
                )
            );
        }

    } catch (error) {

        console.error(
            "Lunch menu loading failed:",
            error
        );

        root.replaceChildren(
            createElement(
                "div",
                "message error-message",
                "Lounaslistojen lataaminen epäonnistui."
            )
        );

        if (updated) {
            updated.textContent = "";
        }
    }
}


/*
 * Käynnistetään sivun latauduttua.
 */

document.addEventListener(
    "DOMContentLoaded",
    loadLunchMenus
);


