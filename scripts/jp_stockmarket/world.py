"""Reads the live game world once per sim day and turns it into market drivers.

Returns {"sector_drift": {sector: annual drift}, "unemployment": rate, "headlines": [(headline, body, sectors, impact)]}
Every probe is optional: missing packs (Seasons, holidays) or API changes just mean no effect.
"""
import services

from jp_stockmarket.utils.log import logger

SEASON_DRIFT = {  # annualised sector drift while the season lasts
    "SUMMER": {"travel": 0.30, "energy": 0.20, "food": 0.10, "garden": 0.15},
    "FALL": {"retail": 0.20, "media": 0.10, "garden": -0.10},
    "WINTER": {"retail": 0.25, "energy": 0.25, "health": 0.15, "travel": -0.20, "realestate": -0.10},
    "SPRING": {"garden": 0.30, "realestate": 0.20, "travel": 0.10},
}
SEASON_HEADLINES = {
    "SUMMER": ("Summer arrives: travel and energy stocks warm up",
               "Vacation bookings climb and air conditioners hum. Analysts expect a strong season for airlines and utilities."),
    "FALL": ("Fall season brings back-to-school shopping",
             "Retailers gear up for a busy autumn, while garden suppliers head into their quiet months."),
    "WINTER": ("Winter sets in: heating bills and holiday shopping rise",
               "Utilities and retailers usually do well in the cold months; airlines brace for storms."),
    "SPRING": ("Spring fever lifts garden and housing stocks",
               "Seed sales are blooming and more Sims are house hunting."),
}


def _season_name():
    ss = services.season_service()
    if ss is None:
        return None
    return str(ss.season).split(".")[-1]


def season_length_days():
    ss = services.season_service()
    if ss is None:
        return None
    try:
        return max(1, int(round(ss.season_length.in_days())))
    except Exception:
        return None


def _weather():
    ws = services.weather_service()
    if ws is None:
        return {}
    from weather.weather_enums import CloudType, PrecipitationType, WeatherEffectType
    get = ws.get_weather_element_value
    return {"temp": get(WeatherEffectType.TEMPERATURE), "rain": get(PrecipitationType.RAIN),
            "snow": get(PrecipitationType.SNOW), "heat": get(CloudType.HEATWAVE), "thunder": get(WeatherEffectType.THUNDER)}


def _holiday_name():
    hh = services.active_household()
    tracker = getattr(hh, "holiday_tracker", None) if hh else None
    hid = tracker.active_holiday_id if tracker else None
    if not hid:
        return None
    try:
        import sims4.resources
        tuning = services.get_instance_manager(sims4.resources.Types.HOLIDAY_DEFINITION).get(hid)
        name = tuning.__name__ if tuning else "holiday"
    except Exception:
        name = "holiday"
    for key, pretty in (("NewYear", "New Year's"), ("Harvest", "Harvestfest"), ("Winter", "Winterfest"),
                        ("Love", "Love Day"), ("Spooky", "Spooky Day"), ("Father", "Father Winter's Day")):
        if key.lower() in name.lower():
            return pretty
    return "the holiday"


def _employment():
    adults = working = 0
    for s in services.sim_info_manager().values():
        if not s.is_human or not s.is_young_adult_or_older or s.is_elder:
            continue
        adults += 1
        if any(c.career_category.name in ("Work", "WorkPartTime", "AdultPartTime", "WorkFromHome")
               for c in s.careers.values()):
            working += 1
    return adults, working


def snapshot(market_state, day):
    """Called by the market at the start of every sim day."""
    seen = market_state.setdefault("world_seen", {})
    out = {"sector_drift": {}, "headlines": []}

    def add(sector, amount):
        out["sector_drift"][sector] = out["sector_drift"].get(sector, 0.0) + amount

    try:
        season = _season_name()
        if season:
            for sector, amount in SEASON_DRIFT.get(season, {}).items():
                add(sector, amount)
            if seen.get("season") not in (None, season):
                h, b = SEASON_HEADLINES[season]
                out["headlines"].append((h, b, tuple(k for k, v in SEASON_DRIFT[season].items() if v > 0), 0.01))
            seen["season"] = season
    except Exception:
        logger.exception("world: season")

    try:
        w = _weather()
        if w:
            if w["heat"] > 0.5 or w["temp"] >= 2:
                add("energy", 0.4); add("food", 0.2); add("travel", -0.1)
                event = "heatwave"
            elif w["snow"] > 0.5 or w["temp"] <= -2:
                add("energy", 0.4); add("health", 0.2); add("travel", -0.3)
                event = "freeze"
            elif w["thunder"] > 0.3 and w["rain"] > 0.1:
                add("finance", -0.2); add("travel", -0.25); add("energy", 0.1)
                event = "storm"
            else:
                event = None
            if event and seen.get("weather") != event:
                out["headlines"].append({
                    "heatwave": ("Heatwave sends power demand soaring", "Utilities are running flat out and cold drinks are flying off the shelves.", ("energy", "food"), 0.012),
                    "freeze": ("Deep freeze grips the region", "Heating demand surges; airlines and car makers report disruption.", ("energy",), 0.01),
                    "storm": ("Severe storms batter the region", "Insurers expect a wave of claims, and flights are being cancelled.", ("finance", "travel"), -0.012),
                }[event])
            seen["weather"] = event
    except Exception:
        logger.exception("world: weather")

    try:
        holiday = _holiday_name()
        if holiday:
            add("retail", 0.3); add("food", 0.2); add("travel", 0.15)
            if seen.get("holiday") != holiday:
                out["headlines"].append(("%s spending boosts retailers" % holiday,
                                         "Shops, bakeries and travel agents report brisk business for the celebrations.",
                                         ("retail", "food"), 0.01))
        seen["holiday"] = holiday
    except Exception:
        logger.exception("world: holiday")

    try:
        adults, working = _employment()
        if adults >= 10:
            raw = 1.0 - working / float(adults)
            base = seen.setdefault("unemployment_base", raw)
            # Sims towns always have many unemployed Sims, so only the change since the market started matters.
            rate = max(0.02, min(0.15, 0.05 + 0.5 * (raw - base)))
            out["unemployment"] = rate
            last = seen.get("unemployment_reported")
            if day % 7 == 5:  # weekly jobs report on Fridays
                if last is not None and abs(rate - last) >= 0.003:
                    better = rate < last
                    out["headlines"].append((
                        "Jobs report: unemployment %s to %.1f%%" % ("falls" if better else "rises", rate * 100),
                        "%d of %d working-age Sims in the region have jobs." % (working, adults),
                        ("retail", "travel", "media"), 0.008 if better else -0.008))
                seen["unemployment_reported"] = rate
    except Exception:
        logger.exception("world: employment")
    return out
