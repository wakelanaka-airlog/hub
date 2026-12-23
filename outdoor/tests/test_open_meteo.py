import io
import json
from datetime import datetime, timezone
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse

import pytest

from outdoor.config import OutdoorConfig
from outdoor import open_meteo
from outdoor.open_meteo import OpenMeteoError, build_url, fetch_current, parse_current
from outdoor.reading import OutdoorReading

CONFIG = OutdoorConfig(latitude=46.95, longitude=7.44)


def _payload(**current):
    values = {
        "time": 1766408400,
        "interval": 900,
        "temperature_2m": 4.2,
        "relative_humidity_2m": 81,
        "weather_code": 3,
        "is_day": 1,
        **current,
    }
    return json.dumps({"latitude": 46.94, "longitude": 7.44, "current": values}).encode()


def test_url_requests_current_values_for_the_rounded_coordinates_over_https():
    url = urlparse(build_url(CONFIG))
    query = parse_qs(url.query)

    assert url.scheme == "https"
    assert url.netloc == "api.open-meteo.com"
    assert url.path == "/v1/forecast"
    assert query["latitude"] == ["46.95"]
    assert query["longitude"] == ["7.44"]
    assert query["current"] == ["temperature_2m,relative_humidity_2m,weather_code,is_day"]
    assert query["timeformat"] == ["unixtime"]


def test_parses_current_values():
    assert parse_current(_payload()) == OutdoorReading(
        time=datetime(2025, 12, 22, 13, 0, tzinfo=timezone.utc),
        temperature_celsius=4.2,
        humidity_percent=81.0,
        weather_code=3,
        is_day=True,
    )


def test_parses_night():
    assert parse_current(_payload(is_day=0)).is_day is False


@pytest.mark.parametrize("body", [b"not json", b"[]", b"{}", json.dumps({"current": []}).encode()])
def test_rejects_malformed_responses(body):
    with pytest.raises(OpenMeteoError):
        parse_current(body)


@pytest.mark.parametrize("field", ["time", "temperature_2m", "relative_humidity_2m", "weather_code", "is_day"])
def test_rejects_missing_field(field):
    payload = json.loads(_payload())
    del payload["current"][field]
    with pytest.raises(OpenMeteoError, match=field):
        parse_current(json.dumps(payload).encode())


@pytest.mark.parametrize(
    "field, value",
    [
        ("temperature_2m", "4.2"),
        ("temperature_2m", None),
        ("temperature_2m", True),
        ("relative_humidity_2m", "81"),
        ("weather_code", 3.5),
        ("time", "2025-12-22T13:00"),
        ("is_day", 2),
    ],
)
def test_rejects_wrong_types(field, value):
    with pytest.raises(OpenMeteoError, match=field):
        parse_current(_payload(**{field: value}))


@pytest.mark.parametrize(
    "field, value",
    [("temperature_2m", -90.0), ("temperature_2m", 70.0), ("relative_humidity_2m", 101), ("weather_code", 100)],
)
def test_rejects_values_outside_physical_range(field, value):
    with pytest.raises(OpenMeteoError, match=field):
        parse_current(_payload(**{field: value}))


class _Response(io.BytesIO):
    def __init__(self, body: bytes, status: int = 200):
        super().__init__(body)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def test_fetch_sends_a_generic_user_agent_with_a_timeout():
    with patch.object(open_meteo._OPENER, "open", return_value=_Response(_payload())) as opener:
        reading = fetch_current(CONFIG)

    request = opener.call_args.args[0]
    assert request.get_header("User-agent") == "airlog-hub"
    assert opener.call_args.kwargs["timeout"] > 0
    assert reading.weather_code == 3


def test_fetch_rejects_an_oversized_response():
    with patch.object(open_meteo._OPENER, "open", return_value=_Response(b" " * (1024 * 1024))):
        with pytest.raises(OpenMeteoError, match="too large"):
            fetch_current(CONFIG)


def test_fetch_rejects_a_non_200_status():
    with patch.object(open_meteo._OPENER, "open", return_value=_Response(_payload(), status=204)):
        with pytest.raises(OpenMeteoError, match="204"):
            fetch_current(CONFIG)


def test_redirects_are_refused_not_followed():
    # A redirect could send the (rounded) location elsewhere, even over plain
    # HTTP - Open-Meteo never redirects this API.
    requested = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requested.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(HTTPError) as error:
            open_meteo._OPENER.open(f"http://127.0.0.1:{server.server_port}/v1/forecast", timeout=5)
    finally:
        server.shutdown()

    assert error.value.code == 302
    assert requested == ["/v1/forecast"]
