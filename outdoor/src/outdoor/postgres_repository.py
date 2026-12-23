from collections.abc import Callable

from outdoor.reading import OutdoorReading


class PostgresOutdoorReadingRepository:
    """Saves readings with a fresh connection each time: polls are 15 min
    apart, and a connection kept open would break on every database restart
    in between."""

    def __init__(self, connect: Callable):
        self._connect = connect

    def save(self, reading: OutdoorReading) -> None:
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO outdoor_measurements "
                    "(time, temperature_celsius, humidity_percent, weather_code, is_day) "
                    "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (time) DO NOTHING",
                    (reading.time, reading.temperature_celsius, reading.humidity_percent,
                     reading.weather_code, reading.is_day),
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
