from dataclasses import fields

from psycopg2.extras import RealDictCursor

from restapi.outdoor.reading import OutdoorReading

_COLUMNS = ", ".join(field.name for field in fields(OutdoorReading))


class PostgresOutdoorReadingRepository:
    def __init__(self, pool):
        self._pool = pool

    def latest(self) -> OutdoorReading | None:
        connection = self._pool.getconn()
        try:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(f"SELECT {_COLUMNS} FROM outdoor_measurements ORDER BY time DESC LIMIT 1")
                row = cursor.fetchone()
        finally:
            self._pool.putconn(connection)
        return OutdoorReading(**row) if row else None
