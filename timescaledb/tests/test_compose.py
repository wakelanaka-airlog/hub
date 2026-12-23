"""Checks docker-compose.yml's database and broker settings."""
import json
import subprocess
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parents[2]


def _compose() -> dict:
    # --env-file /dev/null: never read hub/.env (secrets) for this check.
    result = subprocess.run(
        ["docker", "compose", "--env-file", "/dev/null", "config", "--no-interpolate", "--format", "json"],
        cwd=HUB_DIR, capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)["services"]


def test_database_port_is_reachable_from_the_nas_only():
    # The services reach the database over compose's network; the published
    # port is for manual access on the NAS (or an SSH tunnel), not the LAN.
    ports = _compose()["timescaledb"].get("ports", [])
    assert ports, "no published port - update this test and hub/README.md"
    assert all(port.get("host_ip") == "127.0.0.1" for port in ports)


def test_database_gets_the_collector_role_settings():
    environment = _compose()["timescaledb"]["environment"]
    assert environment["COLLECTOR_DB_USER"] == "${COLLECTOR_DB_USER}"
    assert environment["COLLECTOR_DB_PASSWORD"] == "${COLLECTOR_DB_PASSWORD}"


def test_every_container_rotates_its_logs():
    # Unrotated json-file logs grow until the NAS disk is full.
    for name, service in _compose().items():
        logging = service.get("logging", {})
        assert logging.get("driver") == "json-file", name
        assert logging.get("options", {}).get("max-size"), name
