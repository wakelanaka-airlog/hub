from datetime import datetime, timezone

import pytest

from outdoor.open_meteo import OpenMeteoError
from outdoor.poller import POLL_INTERVAL_SECONDS, poll_once, run_forever
from outdoor.reading import OutdoorReading

READING = OutdoorReading(
    time=datetime(2025, 12, 22, 13, 0, tzinfo=timezone.utc),
    temperature_celsius=4.2,
    humidity_percent=81.0,
    weather_code=3,
    is_day=True,
)


class FakeRepository:
    def __init__(self, error: Exception | None = None):
        self.saved = []
        self._error = error

    def save(self, reading):
        if self._error:
            raise self._error
        self.saved.append(reading)


def test_poll_saves_the_fetched_reading():
    repository = FakeRepository()
    assert poll_once(lambda: READING, repository) is True
    assert repository.saved == [READING]


def test_failed_fetch_is_logged_not_raised(caplog):
    def fetch():
        raise OpenMeteoError("unreachable")

    repository = FakeRepository()
    assert poll_once(fetch, repository) is False
    assert repository.saved == []
    assert "unreachable" in caplog.text


def test_network_error_is_logged_not_raised(caplog):
    def fetch():
        raise OSError("timed out")

    assert poll_once(fetch, FakeRepository()) is False
    assert "timed out" in caplog.text


def test_failed_save_is_logged_not_raised(caplog):
    assert poll_once(lambda: READING, FakeRepository(RuntimeError("db down"))) is False
    assert "db down" in caplog.text


def test_run_forever_polls_then_waits_the_interval():
    # Open-Meteo updates its current values every 15 minutes.
    assert POLL_INTERVAL_SECONDS == 15 * 60
    repository = FakeRepository()
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 3:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_forever(lambda: READING, repository, sleep=sleep)

    assert len(repository.saved) == 3
    assert sleeps == [POLL_INTERVAL_SECONDS] * 3
