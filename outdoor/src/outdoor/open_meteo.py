import json
import math
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from outdoor.config import OutdoorConfig
from outdoor.reading import OutdoorReading

_BASE_URL = "https://api.open-meteo.com/v1/forecast"
_CURRENT_FIELDS = "temperature_2m,relative_humidity_2m,weather_code,is_day"
_TIMEOUT_SECONDS = 10
# A current-weather answer is well under 1 KiB.
_MAX_RESPONSE_BYTES = 64 * 1024
# Generic on purpose: nothing identifying the user goes to the outside service.
_USER_AGENT = "airlog-hub"

_TEMPERATURE_RANGE = (-80.0, 60.0)  # same as outdoor_measurements' CHECK
_HUMIDITY_RANGE = (0.0, 100.0)
_WEATHER_CODE_RANGE = (0, 99)


class OpenMeteoError(ValueError):
    """Raised when Open-Meteo's answer is unusable."""


class _RefuseRedirects(HTTPRedirectHandler):
    """A redirect could send the (rounded) location elsewhere, even over
    plain HTTP. Open-Meteo never redirects this API, so a 3xx is answered
    with an HTTPError instead of being followed."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(_RefuseRedirects())


def build_url(config: OutdoorConfig) -> str:
    return _BASE_URL + "?" + urlencode(
        {
            "latitude": f"{config.latitude:.2f}",
            "longitude": f"{config.longitude:.2f}",
            "current": _CURRENT_FIELDS,
            "timeformat": "unixtime",
        }
    )


def fetch_current(config: OutdoorConfig) -> OutdoorReading:
    request = Request(build_url(config), headers={"User-Agent": _USER_AGENT})
    with _OPENER.open(request, timeout=_TIMEOUT_SECONDS) as response:
        if response.status != 200:
            raise OpenMeteoError(f"unexpected HTTP status {response.status}")
        body = response.read(_MAX_RESPONSE_BYTES + 1)
    if len(body) > _MAX_RESPONSE_BYTES:
        raise OpenMeteoError("response too large")
    return parse_current(body)


def parse_current(body: bytes) -> OutdoorReading:
    try:
        document = json.loads(body)
    except ValueError:
        raise OpenMeteoError("response is not JSON") from None
    current = document.get("current") if isinstance(document, dict) else None
    if not isinstance(current, dict):
        raise OpenMeteoError("response has no 'current' object")

    is_day = _integer(current, "is_day", (0, 1))
    return OutdoorReading(
        time=datetime.fromtimestamp(_integer(current, "time", (0, 2**40)), tz=timezone.utc),
        temperature_celsius=_number(current, "temperature_2m", _TEMPERATURE_RANGE),
        humidity_percent=_number(current, "relative_humidity_2m", _HUMIDITY_RANGE),
        weather_code=_integer(current, "weather_code", _WEATHER_CODE_RANGE),
        is_day=is_day == 1,
    )


def _field(current: dict, name: str):
    if name not in current:
        raise OpenMeteoError(f"'{name}' missing")
    return current[name]


def _number(current: dict, name: str, value_range: tuple[float, float]) -> float:
    value = _field(current, name)
    # bool is an int subclass - reject it explicitly.
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise OpenMeteoError(f"'{name}' is not a number")
    if not value_range[0] <= value <= value_range[1]:
        raise OpenMeteoError(f"'{name}' outside {value_range[0]:g}..{value_range[1]:g}")
    return float(value)


def _integer(current: dict, name: str, value_range: tuple[int, int]) -> int:
    value = _field(current, name)
    if isinstance(value, bool) or not isinstance(value, int):
        raise OpenMeteoError(f"'{name}' is not an integer")
    if not value_range[0] <= value <= value_range[1]:
        raise OpenMeteoError(f"'{name}' outside {value_range[0]}..{value_range[1]}")
    return value
