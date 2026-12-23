from datetime import datetime, timezone
from pathlib import Path

import psycopg2
import pytest
from testcontainers.community.postgres import PostgresContainer

from outdoor.postgres_repository import PostgresOutdoorReadingRepository
from outdoor.reading import OutdoorReading

TIMESCALEDB_INIT_DIR = Path(__file__).resolve().parents[2] / "timescaledb" / "init"

READING = OutdoorReading(
    time=datetime(2025, 12, 22, 13, 0, tzinfo=timezone.utc),
    temperature_celsius=-12.5,
    humidity_percent=81.0,
    weather_code=71,
    is_day=False,
)


@pytest.fixture
def database_url():
    with PostgresContainer("timescale/timescaledb:latest-pg16", driver=None) as postgres:
        url = postgres.get_connection_url()
        connection = psycopg2.connect(url)
        with connection.cursor() as cursor:
            cursor.execute((TIMESCALEDB_INIT_DIR / "003-outdoor-measurements.sql").read_text())
        connection.commit()
        connection.close()
        yield url


def _rows(url):
    connection = psycopg2.connect(url)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT time, temperature_celsius, humidity_percent, weather_code, is_day FROM outdoor_measurements"
            )
            return cursor.fetchall()
    finally:
        connection.close()


def test_save_persists_reading(database_url):
    PostgresOutdoorReadingRepository(lambda: psycopg2.connect(database_url)).save(READING)

    rows = _rows(database_url)
    assert len(rows) == 1
    time, temperature, humidity, weather_code, is_day = rows[0]
    assert time == READING.time
    assert temperature == -12.5
    assert humidity == 81.0
    assert weather_code == 71
    assert is_day is False


def test_saving_the_same_reading_twice_keeps_one_row(database_url):
    # Open-Meteo returns the same current values until its next 15-min update.
    repository = PostgresOutdoorReadingRepository(lambda: psycopg2.connect(database_url))
    repository.save(READING)
    repository.save(READING)

    assert len(_rows(database_url)) == 1


def test_save_rejects_a_reading_outside_the_physical_range(database_url):
    repository = PostgresOutdoorReadingRepository(lambda: psycopg2.connect(database_url))
    invalid = OutdoorReading(READING.time, 25.0, 140.0, 3, True)

    with pytest.raises(psycopg2.errors.CheckViolation):
        repository.save(invalid)
    assert _rows(database_url) == []


def test_each_save_uses_a_fresh_connection_and_closes_it(database_url):
    # Polls are 15 min apart: a connection kept open would break on every
    # database restart in between.
    connections = []

    def connect():
        connection = psycopg2.connect(database_url)
        connections.append(connection)
        return connection

    repository = PostgresOutdoorReadingRepository(connect)
    repository.save(READING)

    assert len(connections) == 1
    assert connections[0].closed
