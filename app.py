import os
import time
from datetime import datetime
from urllib.parse import quote_plus

import requests
from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify


load_dotenv()

WEATHER_API_KEY = os.getenv("WEATHER_API_KEY")
CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "600"))

app = Flask(__name__)

# Simple in-memory cache: { key: (timestamp, data) }
_cache = {}


class WeatherError(Exception):
    pass


def _get_cached(city_key: str):
    entry = _cache.get(city_key)
    if not entry:
        return None
    ts, data = entry
    if time.time() - ts > CACHE_TTL:
        _cache.pop(city_key, None)
        return None
    return data


def _set_cache(city_key: str, data):
    _cache[city_key] = (time.time(), data)


def fetch_weather_from_provider(city: str) -> dict:
    """Fetch current weather from WeatherAPI.com and return a unified dict.

    Raises WeatherError on provider or network issues.
    """
    if not WEATHER_API_KEY:
        raise WeatherError("Missing WEATHER_API_KEY environment variable")

    url = f"http://api.weatherapi.com/v1/current.json?key={WEATHER_API_KEY}&q={quote_plus(city)}"
    try:
        resp = requests.get(url, timeout=8)
    except requests.RequestException as exc:
        raise WeatherError(f"Network error: {exc}") from exc

    if resp.status_code == 401:
        raise WeatherError("Invalid or unauthorized API key (401)")
    if resp.status_code == 400:
        raise WeatherError("Bad request to weather provider (400)")
    if resp.status_code == 429:
        raise WeatherError("Rate limit exceeded (429). Try again later.")
    if resp.status_code >= 500:
        raise WeatherError("Weather provider error (5xx). Try again later.")

    try:
        payload = resp.json()
    except ValueError:
        raise WeatherError("Invalid JSON returned from provider")

    # Provider may include error info in JSON
    if "error" in payload:
        message = payload.get("error", {}).get("message") or "Unknown provider error"
        raise WeatherError(message)

    loc = payload.get("location", {})
    cur = payload.get("current", {})

    icon_url = cur.get("condition", {}).get("icon")
    if icon_url and icon_url.startswith("//"):
        icon_url = f"https:{icon_url}"

    unified = {
        "city": loc.get("name"),
        "region": loc.get("region"),
        "country": loc.get("country"),
        "temp_c": cur.get("temp_c"),
        "feelslike_c": cur.get("feelslike_c"),
        "humidity": cur.get("humidity"),
        "wind_kph": cur.get("wind_kph"),
        "condition_text": cur.get("condition", {}).get("text"),
        "icon_url": icon_url,
        "last_updated": cur.get("last_updated"),
    }

    return unified


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/weather")
def weather():
    city = request.args.get("city", "")
    if not city or not city.strip():
        return render_template("error.html", message="Please provide a city name."), 400

    normalized = city.strip().lower()
    cached = _get_cached(normalized)
    if cached:
        source = "cache"
        data = cached
    else:
        try:
            data = fetch_weather_from_provider(city)
            _set_cache(normalized, data)
            source = "provider"
        except WeatherError as exc:
            return render_template("error.html", message=str(exc)), 502

    # Add a small helper field
    data["source"] = source
    data["queried_city"] = city
    data["timestamp"] = datetime.utcnow().isoformat() + "Z"

    return render_template("weather.html", weather=data)


@app.route('/api/weather')
def api_weather():
    city = request.args.get('city', '')
    if not city or not city.strip():
        return jsonify({"error": "Please provide a city name."}), 400

    normalized = city.strip().lower()
    cached = _get_cached(normalized)
    if cached:
        source = "cache"
        data = cached
    else:
        try:
            data = fetch_weather_from_provider(city)
            _set_cache(normalized, data)
            source = "provider"
        except WeatherError as exc:
            return jsonify({"error": str(exc)}), 502

    out = dict(data)
    out["source"] = source
    out["queried_city"] = city
    out["timestamp"] = datetime.utcnow().isoformat() + "Z"

    return jsonify(out)


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
