from datetime import datetime, timezone
from pathlib import Path

import psycopg2
import pytest
from psycopg2.pool import ThreadedConnectionPool
from testcontainers.community.postgres import PostgresContainer

from restapi.outdoor.postgres_repository import PostgresOutdoorReadingRepository
from restapi.outdoor.reading import OutdoorReading

TIMESCALEDB_INIT_DIR = Path(__file__).resolve().parents[3] / "timescaledb" / "init"


@pytest.fixture
def database():
    with PostgresContainer("timescale/timescaledb:latest-pg16", driver=None) as postgres:
        connection = psycopg2.connect(postgres.get_connection_url())
        with connection.cursor() as cursor:
            cursor.execute((TIMESCALEDB_INIT_DIR / "003-outdoor-measurements.sql").read_text())
        connection.commit()
        pool = ThreadedConnectionPool(1, 2, postgres.get_connection_url())
        yield connection, PostgresOutdoorReadingRepository(pool)
        pool.closeall()
        connection.close()


def _seed(connection, time, temperature, humidity, weather_code, is_day):
    with connection.cursor() as cursor:
        cursor.execute("INSERT INTO outdoor_measurements VALUES (%s, %s, %s, %s, %s)",
                       (time, temperature, humidity, weather_code, is_day))
    connection.commit()


def test_latest_is_none_without_readings(database):
    _, repository = database
    assert repository.latest() is None


def test_latest_returns_the_newest_reading(database):
    connection, repository = database
    _seed(connection, datetime(2025, 12, 22, 12, 45, tzinfo=timezone.utc), 3.9, 83.0, 45, True)
    _seed(connection, datetime(2025, 12, 22, 13, 0, tzinfo=timezone.utc), 4.2, 81.0, 3, False)

    assert repository.latest() == OutdoorReading(
        time=datetime(2025, 12, 22, 13, 0, tzinfo=timezone.utc),
        temperature_celsius=pytest.approx(4.2),
        humidity_percent=81.0,
        weather_code=3,
        is_day=False,
    )
