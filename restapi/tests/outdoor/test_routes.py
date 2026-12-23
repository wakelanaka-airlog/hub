from datetime import datetime, timezone

from fastapi.testclient import TestClient

from restapi.app import create_app
from restapi.outdoor.reading import OutdoorReading

API_KEY = "test-api-key"

READING = OutdoorReading(
    time=datetime(2025, 12, 22, 13, 0, tzinfo=timezone.utc),
    temperature_celsius=4.2,
    humidity_percent=81.0,
    weather_code=3,
    is_day=True,
)


class FakeAirReadingRepository:
    def list_rooms(self):
        return []


class FakeOutdoorReadingRepository:
    def __init__(self, reading: OutdoorReading | None):
        self._reading = reading

    def latest(self) -> OutdoorReading | None:
        return self._reading


def _client(reading: OutdoorReading | None = READING) -> TestClient:
    return TestClient(create_app(FakeAirReadingRepository(), api_key=API_KEY,
                                 outdoor_repository=FakeOutdoorReadingRepository(reading)))


def test_latest_returns_the_newest_outdoor_reading():
    response = _client().get("/outdoor/latest", headers={"X-API-Key": API_KEY})

    assert response.status_code == 200
    assert response.json() == {
        "time": "2025-12-22T13:00:00Z",
        "temperature_celsius": 4.2,
        "humidity_percent": 81.0,
        "weather_code": 3,
        "is_day": True,
    }


def test_latest_is_404_before_the_first_reading():
    response = _client(None).get("/outdoor/latest", headers={"X-API-Key": API_KEY})
    assert response.status_code == 404


def test_latest_requires_the_api_key():
    assert _client().get("/outdoor/latest").status_code == 401
    assert _client().get("/outdoor/latest", headers={"X-API-Key": "wrong"}).status_code == 401
