import requests
from typing import Optional
from app.utils.config import settings
from app.utils.logger import logger

class WeatherService:
    """Service to fetch daily weather updates for the morning digest."""

    def __init__(self):
        self.enabled = settings.ENABLE_WEATHER
        self.location = settings.WEATHER_LOCATION
        self.api_key = settings.OPENWEATHERMAP_API_KEY

    def get_weather_summary(self, location_override: Optional[str] = None) -> str:
        """Fetches the current weather summary for the digest."""
        if not self.enabled:
            return ""
            
        loc = location_override or self.location
        if not loc:
            return ""

        if self.api_key:
            return self._fetch_open_weather(loc)
        else:
            return self._fetch_wttr_in(loc)

    def _fetch_open_weather(self, location: str) -> str:
        """Fetches weather from OpenWeatherMap API."""
        url = "http://api.openweathermap.org/data/2.5/weather"
        params = {
            "q": location,
            "appid": self.api_key,
            "units": "metric"
        }
        try:
            logger.info(f"Fetching weather for {location} from OpenWeatherMap...")
            response = requests.get(url, params=params, timeout=10)
            if response.status_code == 200:
                data = response.json()
                temp = data["main"]["temp"]
                desc = data["weather"][0]["description"].capitalize()
                humidity = data["main"]["humidity"]
                return f"🌤️ Weather in {location}: {desc}, {temp}°C, Humidity: {humidity}%"
            else:
                logger.error(f"OpenWeatherMap returned code {response.status_code}: {response.text}")
                return self._fetch_wttr_in(location)  # Fallback to wttr.in
        except Exception as e:
            logger.error(f"Failed to fetch weather from OpenWeatherMap: {e}")
            return self._fetch_wttr_in(location)

    def _fetch_wttr_in(self, location: str) -> str:
        """Fetches weather from the free wttr.in service."""
        # wttr.in format=3 returns: "Location: condition temp" (e.g. "Mumbai: ⛅️ +29°C")
        url = f"https://wttr.in/{location}?format=3"
        try:
            logger.info(f"Fetching weather for {location} from wttr.in...")
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                weather_text = response.text.strip()
                # Ensure the text is clean
                if "error" in weather_text.lower() or "sorry" in weather_text.lower():
                    return ""
                return f"🌤️ Weather: {weather_text}"
            else:
                logger.warning(f"wttr.in returned status code {response.status_code}")
                return ""
        except Exception as e:
            logger.warning(f"Failed to fetch weather from wttr.in: {e}")
            return ""
