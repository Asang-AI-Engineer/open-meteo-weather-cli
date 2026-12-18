# 01-weather-cli

A command-line tool that shows a daily weather forecast for any city using the free [Open-Meteo](https://open-meteo.com/) API. No API key needed.

## Setup
Requires [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/<your-username>/01-weather-cli.git
cd 01-weather-cli
uv sync
```

## Usage
```bash
uv run main.py --city Lahore --days 3
uv run main.py --city "New York"        # days defaults to 3
```

- `--city` (required): city name
- `--days` (optional, 1-16): number of forecast days

## Features
- Caches results in `cache/` as JSON for 1 hour
- Unknown city: shows a friendly error
- Offline: falls back to older cached data if available