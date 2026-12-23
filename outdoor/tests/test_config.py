import pytest

from outdoor.config import ConfigError, OutdoorConfig


def _env(**values):
    return {"OUTDOOR_LATITUDE": "46.9512", "OUTDOOR_LONGITUDE": "7.4389", **values}


def test_reads_coordinates_rounded_to_two_decimals():
    # ~1 km: plenty for the weather, and the exact location never leaves the hub.
    config = OutdoorConfig.from_environment(_env())
    assert config.latitude == 46.95
    assert config.longitude == 7.44


def test_rounds_negative_coordinates():
    config = OutdoorConfig.from_environment(_env(OUTDOOR_LATITUDE="-33.8688", OUTDOOR_LONGITUDE="-151.2093"))
    assert config.latitude == -33.87
    assert config.longitude == -151.21


@pytest.mark.parametrize("name", ["OUTDOOR_LATITUDE", "OUTDOOR_LONGITUDE"])
def test_missing_coordinate_fails_with_its_name(name):
    env = _env()
    del env[name]
    with pytest.raises(ConfigError, match=name):
        OutdoorConfig.from_environment(env)


@pytest.mark.parametrize("value", ["", "changeme", "nan", "inf", "47,3"])
def test_non_numeric_latitude_fails(value):
    with pytest.raises(ConfigError, match="OUTDOOR_LATITUDE"):
        OutdoorConfig.from_environment(_env(OUTDOOR_LATITUDE=value))


def test_latitude_outside_range_fails():
    with pytest.raises(ConfigError, match="OUTDOOR_LATITUDE"):
        OutdoorConfig.from_environment(_env(OUTDOOR_LATITUDE="90.5"))


def test_longitude_outside_range_fails():
    with pytest.raises(ConfigError, match="OUTDOOR_LONGITUDE"):
        OutdoorConfig.from_environment(_env(OUTDOOR_LONGITUDE="-180.1"))


def test_error_message_does_not_contain_the_value():
    # Logs must not leak the location, not even a mistyped one.
    with pytest.raises(ConfigError) as error:
        OutdoorConfig.from_environment(_env(OUTDOOR_LONGITUDE="7,4389"))
    assert "7,4389" not in str(error.value)
