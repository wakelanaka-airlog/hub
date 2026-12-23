from dataclasses import fields
from datetime import datetime, timedelta

from psycopg2.extras import RealDictCursor

from restapi.air.reading import AirHistoryBucket, AirReading

# Buckets per requested range: about one per 2 px of the dashboard's ~1100 px
# wide chart. Each bucket also carries the true min/max of its readings, so
# drawn as a min/max band nothing is lost at that resolution.
HISTORY_TARGET_POINTS = 600

_MIN_BUCKET_WIDTH = timedelta(seconds=30)


def bucket_width_for_range(span: timedelta) -> timedelta:
    return max(span / HISTORY_TARGET_POINTS, _MIN_BUCKET_WIDTH)


class PostgresAirReadingRepository:
    def __init__(self, pool):
        self._pool = pool

    def list_rooms(self) -> list[str]:
        rows = self._query("SELECT DISTINCT room FROM air_measurements ORDER BY room")
        return [room for (room,) in rows]

    def latest(self) -> list[AirReading]:
        rows = self._query(
            "SELECT DISTINCT ON (room) room, time, co2_ppm, temperature_celsius, humidity_percent "
            "FROM air_measurements ORDER BY room, time DESC"
        )
        return [self._to_reading(row) for row in rows]

    def latest_for_room(self, room: str) -> AirReading | None:
        rows = self._query(
            "SELECT room, time, co2_ppm, temperature_celsius, humidity_percent "
            "FROM air_measurements WHERE room = %s ORDER BY time DESC LIMIT 1",
            (room,),
        )
        return self._to_reading(rows[0]) if rows else None

    def history(self, room: str, start: datetime, end: datetime, limit: int) -> list[AirHistoryBucket]:
        bucket_width = bucket_width_for_range(end - start)
        # Every column is aliased to its AirHistoryBucket field and read by
        # name: a renamed or missing column fails loudly instead of silently
        # shifting values into the wrong field.
        rows = self._query_named(
            "SELECT room, time_bucket(%s, time) AS time, "
            "round(avg(co2_ppm))::integer AS co2_ppm, "
            "min(co2_ppm) AS co2_ppm_min, max(co2_ppm) AS co2_ppm_max, "
            "avg(temperature_celsius)::real AS temperature_celsius, "
            "min(temperature_celsius) AS temperature_celsius_min, "
            "max(temperature_celsius) AS temperature_celsius_max, "
            "avg(humidity_percent)::real AS humidity_percent, "
            "min(humidity_percent) AS humidity_percent_min, "
            "max(humidity_percent) AS humidity_percent_max, "
            "count(*)::integer AS sample_count "
            "FROM air_measurements WHERE room = %s AND time >= %s AND time <= %s "
            "GROUP BY room, time_bucket(%s, time) ORDER BY time ASC LIMIT %s",
            (bucket_width, room, start, end, bucket_width, limit),
        )
        return [self._to_bucket(row) for row in rows]

    def _query(self, sql: str, params: tuple = ()) -> list[tuple]:
        connection = self._pool.getconn()
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                return cursor.fetchall()
        finally:
            self._pool.putconn(connection)

    def _query_named(self, sql: str, params: tuple = ()) -> list[dict]:
        connection = self._pool.getconn()
        try:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(sql, params)
                return cursor.fetchall()
        finally:
            self._pool.putconn(connection)

    @staticmethod
    def _to_bucket(row: dict) -> AirHistoryBucket:
        expected = {field.name for field in fields(AirHistoryBucket)}
        if set(row) != expected:
            raise ValueError(f"history row columns {sorted(row)} don't match AirHistoryBucket {sorted(expected)}")
        return AirHistoryBucket(**row)

    @staticmethod
    def _to_reading(row: tuple) -> AirReading:
        room, time, co2_ppm, temperature_celsius, humidity_percent = row
        return AirReading(
            room=room,
            time=time,
            co2_ppm=co2_ppm,
            temperature_celsius=temperature_celsius,
            humidity_percent=humidity_percent,
        )
