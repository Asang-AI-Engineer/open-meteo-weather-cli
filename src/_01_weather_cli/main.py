import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_DIR = Path(__file__).parent / "cache"
CACHE_MAX_AGE = 60 * 60  # 1 hour, in seconds


class CityNotFound(Exception):
    pass


# ---------- CLI ----------
def parse_args():
    parser = argparse.ArgumentParser(description="Weather forecast from Open-Meteo")
    parser.add_argument("--city", required=True, help="City name, e.g. Lahore")
    parser.add_argument("--days", type=int, default=3, help="Number of days (1-16)")
    args = parser.parse_args()

    if not args.city.strip():
        parser.error("--city cannot be empty")
    if not 1 <= args.days <= 16:
        parser.error("--days must be between 1 and 16")
    return args


# ---------- Cache ----------
def cache_path(city, days):
    safe_name = city.strip().lower().replace(" ", "_")
    return CACHE_DIR / f"{safe_name}_{days}.json"


def load_cache(path, max_age=None):
    """Return cached data, or None if missing/corrupt/too old."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if max_age is not None and time.time() - data.get("saved_at", 0) > max_age:
        return None
    return data


def save_cache(path, data):
    CACHE_DIR.mkdir(exist_ok=True)
    data["saved_at"] = time.time()
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ---------- API ----------
async def geocode(client, city):
    resp = await client.get(GEO_URL, params={"name": city, "count": 1})
    resp.raise_for_status()
    results = resp.json().get("results")
    if not results:
        raise CityNotFound(city)
    place = results[0]
    return {
        "name": place["name"],
        "country": place.get("country", ""),
        "latitude": place["latitude"],
        "longitude": place["longitude"],
    }


async def get_forecast(client, lat, lon, days):
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
        "timezone": "auto",
        "forecast_days": days,
    }
    resp = await client.get(FORECAST_URL, params=params)
    resp.raise_for_status()
    return resp.json()["daily"]


async def fetch_weather(city, days):
    async with httpx.AsyncClient(timeout=10) as client:
        place = await geocode(client, city)
        daily = await get_forecast(client, place["latitude"], place["longitude"], days)
    return {"place": place, "daily": daily}


# ---------- Output ----------
def print_summary(data, from_cache=False):
    place = data["place"]
    daily = data["daily"]
    title = f"{place['name']}, {place['country']}".strip(", ")
    tag = "  (cached)" if from_cache else ""

    print(f"\nWeather for {title}{tag}")
    print("-" * 42)
    rows = zip(
        daily["time"],
        daily["temperature_2m_min"],
        daily["temperature_2m_max"],
        daily["precipitation_sum"],
    )
    for date, tmin, tmax, rain in rows:
        print(f"{date}   {tmin:5.1f}°C to {tmax:5.1f}°C   rain {rain or 0:4.1f} mm")
    print()


# ---------- Main ----------
async def main():
    args = parse_args()
    path = cache_path(args.city, args.days)

    # 1. Fresh cache? Use it and skip the network.
    cached = load_cache(path, max_age=CACHE_MAX_AGE)
    if cached:
        print_summary(cached, from_cache=True)
        return

    # 2. Otherwise fetch from the API.
    try:
        data = await fetch_weather(args.city, args.days)
    except CityNotFound:
        print(f"Error: couldn't find a city called '{args.city}'. Check the spelling.", file=sys.stderr)
        sys.exit(1)
    except httpx.HTTPStatusError as e:
        print(f"Error: weather service returned HTTP {e.response.status_code}. Try again later.", file=sys.stderr)
        sys.exit(1)
    except httpx.RequestError:
        # Offline or timeout: fall back to old cache if we have any.
        stale = load_cache(path)
        if stale:
            print("You seem to be offline. Showing older cached data.", file=sys.stderr)
            print_summary(stale, from_cache=True)
            return
        print("Error: no internet connection and no cached data for this city.", file=sys.stderr)
        sys.exit(1)

    save_cache(path, data)
    print_summary(data)


if __name__ == "__main__":
    asyncio.run(main())