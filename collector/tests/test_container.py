from pathlib import Path

DOCKERFILE = Path(__file__).resolve().parents[1] / "Dockerfile"


def _instructions(keyword: str) -> list[str]:
    return [
        line.split(None, 1)[1].strip()
        for line in DOCKERFILE.read_text().splitlines()
        if line.strip().upper().startswith(keyword + " ")
    ]


def test_service_runs_as_a_non_root_user():
    # A compromised service must not be root inside its container.
    users = _instructions("USER")
    assert users, "Dockerfile sets no USER - the service would run as root"
    assert users[-1] not in ("root", "0", "0:0")


def test_user_is_set_before_the_service_starts():
    lines = [line.strip().upper() for line in DOCKERFILE.read_text().splitlines()]
    last_user = max(i for i, line in enumerate(lines) if line.startswith("USER "))
    command = max(i for i, line in enumerate(lines) if line.startswith(("CMD ", "ENTRYPOINT ")))
    assert last_user < command


# --- docker-compose.yml ----------------------------------------------------
import json
import subprocess

HUB_DIR = Path(__file__).resolve().parents[2]
SERVICE = "collector"


def _compose_service() -> dict:
    # --env-file /dev/null: never read hub/.env (secrets) for this check.
    result = subprocess.run(
        ["docker", "compose", "--env-file", "/dev/null", "config", "--no-interpolate", "--format", "json"],
        cwd=HUB_DIR, capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)["services"][SERVICE]


def test_container_is_locked_down():
    # The service writes no files and needs no Linux capabilities.
    service = _compose_service()
    assert service.get("read_only") is True
    assert service.get("cap_drop") == ["ALL"]
    assert "no-new-privileges:true" in service.get("security_opt", [])


def test_container_logs_are_rotated():
    logging = _compose_service().get("logging", {})
    assert logging.get("driver") == "json-file"
    assert logging.get("options", {}).get("max-size")


def test_collector_connects_with_its_own_role_not_the_superuser():
    environment = _compose_service()["environment"]
    assert environment["POSTGRES_USER"] == "${COLLECTOR_DB_USER}"
    assert environment["POSTGRES_PASSWORD"] == "${COLLECTOR_DB_PASSWORD}"
