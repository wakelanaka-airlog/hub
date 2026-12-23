"""Runs the real init scripts in a TimescaleDB container and checks each
service's least-privilege role: collector and outdoor may only insert their
readings, the REST API may only read."""
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
import pytest
from testcontainers.community.postgres import PostgresContainer

TIMESCALEDB_INIT_DIR = Path(__file__).resolve().parents[1] / "init"
# A quote in a password must not break (or inject into) the role scripts.
OUTDOOR_PASSWORD = "out'door pass"
RESTAPI_PASSWORD = "rest'api pass"
COLLECTOR_PASSWORD = "coll'ector pass"


@pytest.fixture(scope="module")
def database():
    container = PostgresContainer("timescale/timescaledb:latest-pg16", driver=None)
    container.with_volume_mapping(str(TIMESCALEDB_INIT_DIR), "/init", mode="ro")
    with container as postgres:
        environment = {
            "POSTGRES_USER": postgres.username,
            "POSTGRES_DB": postgres.dbname,
            "RESTAPI_DB_USER": "restapi",
            "RESTAPI_DB_PASSWORD": RESTAPI_PASSWORD,
            "OUTDOOR_DB_USER": "outdoor",
            "OUTDOOR_DB_PASSWORD": OUTDOOR_PASSWORD,
            "COLLECTOR_DB_USER": "collector_writer",
            "COLLECTOR_DB_PASSWORD": COLLECTOR_PASSWORD,
        }
        docker = postgres.get_wrapped_container()
        for script in sorted(TIMESCALEDB_INIT_DIR.iterdir()):
            if script.suffix == ".sql":
                command = ["psql", "-v", "ON_ERROR_STOP=1", "-U", postgres.username, "-d", postgres.dbname,
                           "-f", f"/init/{script.name}"]
            else:
                command = ["bash", f"/init/{script.name}"]
            exit_code, output = docker.exec_run(command, environment=environment)
            assert exit_code == 0, output.decode()
        yield postgres


def _connect(postgres, user, password):
    return psycopg2.connect(host=postgres.get_container_host_ip(), port=postgres.get_exposed_port(5432),
                            user=user, password=password, dbname=postgres.dbname)


def test_outdoor_role_can_insert_outdoor_readings(database):
    connection = _connect(database, "outdoor", OUTDOOR_PASSWORD)
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO outdoor_measurements VALUES (%s, 4.2, 81, 3, true) ON CONFLICT (time) DO NOTHING",
            (datetime(2025, 12, 22, 13, 0, tzinfo=timezone.utc),),
        )
    connection.commit()
    connection.close()


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM outdoor_measurements",
        "SELECT temperature_celsius FROM outdoor_measurements",
        "DELETE FROM outdoor_measurements",
        "SELECT * FROM air_measurements",
        "INSERT INTO air_measurements VALUES (now(), 'x', 400, 20, 50)",
    ],
)
def test_outdoor_role_can_do_nothing_else(database, statement):
    connection = _connect(database, "outdoor", OUTDOOR_PASSWORD)
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        with connection.cursor() as cursor:
            cursor.execute(statement)
    connection.close()


def test_restapi_role_can_read_outdoor_readings(database):
    connection = _connect(database, "restapi", RESTAPI_PASSWORD)
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM outdoor_measurements")
    connection.close()


def test_restapi_role_cannot_write_outdoor_readings(database):
    connection = _connect(database, "restapi", RESTAPI_PASSWORD)
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        with connection.cursor() as cursor:
            cursor.execute("INSERT INTO outdoor_measurements VALUES (now(), 4.2, 81, 3, true)")
    connection.close()


def test_restapi_role_can_read_air_readings_and_nothing_else(database):
    connection = _connect(database, "restapi", RESTAPI_PASSWORD)
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM air_measurements")
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM air_measurements")
    connection.close()


def test_restapi_role_script_can_run_again(database):
    environment = {"POSTGRES_USER": database.username, "POSTGRES_DB": database.dbname,
                   "RESTAPI_DB_USER": "restapi", "RESTAPI_DB_PASSWORD": RESTAPI_PASSWORD}
    exit_code, output = database.get_wrapped_container().exec_run(
        ["bash", "/init/002-restapi-role.sh"], environment=environment)
    assert exit_code == 0, output.decode()


def test_role_script_can_run_again_on_an_existing_database(database):
    # Existing NAS volumes get the scripts applied by hand - maybe twice.
    environment = {"POSTGRES_USER": database.username, "POSTGRES_DB": database.dbname,
                   "RESTAPI_DB_USER": "restapi", "OUTDOOR_DB_USER": "outdoor",
                   "OUTDOOR_DB_PASSWORD": OUTDOOR_PASSWORD}
    exit_code, output = database.get_wrapped_container().exec_run(
        ["bash", "/init/004-outdoor-role.sh"], environment=environment)
    assert exit_code == 0, output.decode()


def _run_script(postgres, script, environment):
    return postgres.get_wrapped_container().exec_run(
        ["bash", f"/init/{script}"],
        environment={"POSTGRES_USER": postgres.username, "POSTGRES_DB": postgres.dbname, **environment})


def test_collector_role_can_insert_air_readings_skipping_duplicates(database):
    # Exactly the collector's statement (collector/air/postgres_repository.py).
    connection = _connect(database, "collector_writer", COLLECTOR_PASSWORD)
    reading = (datetime(2025, 12, 22, 13, 0, tzinfo=timezone.utc), "bedroom", 612, 21.4, 48.0)
    for _ in range(2):
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO air_measurements (time, room, co2_ppm, temperature_celsius, humidity_percent) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (room, time) DO NOTHING",
                reading,
            )
        connection.commit()
    connection.close()


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM air_measurements",
        "UPDATE air_measurements SET co2_ppm = 0",
        "SELECT * FROM outdoor_measurements",
        "INSERT INTO outdoor_measurements VALUES (now(), 4.2, 81, 3, true)",
        "CREATE TABLE public.evil (x int)",
        "DROP TABLE air_measurements",
    ],
)
def test_collector_role_can_do_nothing_else(database, statement):
    connection = _connect(database, "collector_writer", COLLECTOR_PASSWORD)
    with pytest.raises((psycopg2.errors.InsufficientPrivilege, psycopg2.errors.ProgrammingError)):
        with connection.cursor() as cursor:
            cursor.execute(statement)
    connection.close()


def test_collector_role_has_table_level_grants_only(database):
    # Column grants (SELECT (room, time)) are copied by column name to
    # TimescaleDB's internal compressed table - on the NAS's database (built
    # by the older migrations) that failed with 'column "room" of relation
    # "_compressed_hypertable_2" does not exist'. Table-level grants are
    # copied without column names.
    admin = _connect(database, database.username, database.password)
    with admin.cursor() as cursor:
        cursor.execute("SELECT string_agg(privilege_type, ',' ORDER BY privilege_type) "
                       "FROM information_schema.role_table_grants "
                       "WHERE grantee = 'collector_writer' AND table_name = 'air_measurements'")
        table_grants = cursor.fetchone()[0]
    admin.close()
    assert table_grants == "INSERT,SELECT"


def test_collector_role_is_no_superuser(database):
    connection = _connect(database, "collector_writer", COLLECTOR_PASSWORD)
    with connection.cursor() as cursor:
        cursor.execute("SELECT rolsuper, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = current_user")
        assert cursor.fetchone() == (False, False, False)
    connection.close()


def test_collector_role_script_can_run_again(database):
    exit_code, output = _run_script(database, "005-collector-role.sh", {
        "COLLECTOR_DB_USER": "collector_writer", "COLLECTOR_DB_PASSWORD": COLLECTOR_PASSWORD})
    assert exit_code == 0, output.decode()


def test_collector_role_script_refuses_the_superuser(database):
    # Existing databases name their superuser "collector" (old .env.example):
    # reusing that name must fail loudly, not reset the superuser's password
    # and leave the collector a superuser.
    exit_code, output = _run_script(database, "005-collector-role.sh", {
        "COLLECTOR_DB_USER": database.username, "COLLECTOR_DB_PASSWORD": "other"})
    assert exit_code != 0
    assert "superuser" in output.decode()
    connection = _connect(database, database.username, database.password)
    connection.close()


def test_collector_role_script_works_once_chunks_are_compressed(database):
    # A real database compresses chunks after 2 days (001's policy); the
    # grants must still apply then - this failed on the NAS, never on an
    # empty test database.
    admin = _connect(database, database.username, database.password)
    admin.autocommit = True
    with admin.cursor() as cursor:
        cursor.execute(
            "INSERT INTO air_measurements VALUES (now() - interval '10 days', 'kitchen', 500, 21, 45) "
            "ON CONFLICT DO NOTHING")
        cursor.execute("SELECT count(compress_chunk(c, true)) FROM show_chunks('air_measurements') c")
        assert cursor.fetchone()[0] >= 1
    admin.close()

    exit_code, output = _run_script(database, "005-collector-role.sh", {
        "COLLECTOR_DB_USER": "collector_writer", "COLLECTOR_DB_PASSWORD": COLLECTOR_PASSWORD})
    assert exit_code == 0, output.decode()

    # ...and the collector can still store a (late) reading.
    connection = _connect(database, "collector_writer", COLLECTOR_PASSWORD)
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO air_measurements (time, room, co2_ppm, temperature_celsius, humidity_percent) "
            "VALUES (now(), 'kitchen', 600, 21, 45) ON CONFLICT (room, time) DO NOTHING")
    connection.commit()
    connection.close()
