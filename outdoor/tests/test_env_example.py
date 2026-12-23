from pathlib import Path

import pytest

from outdoor.config import ConfigError, OutdoorConfig

ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"


def _example_values() -> dict[str, str]:
    values = {}
    for line in ENV_EXAMPLE.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def test_env_example_lists_both_coordinates():
    values = _example_values()
    assert "OUTDOOR_LATITUDE" in values
    assert "OUTDOOR_LONGITUDE" in values


def test_env_example_holds_no_real_coordinates():
    # The committed example must never carry a usable location.
    with pytest.raises(ConfigError):
        OutdoorConfig.from_environment(_example_values())
