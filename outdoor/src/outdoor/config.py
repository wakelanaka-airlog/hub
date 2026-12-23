import math
from collections.abc import Mapping
from dataclasses import dataclass

# Two decimals are ~1 km: plenty for the weather, and the exact location
# never leaves the hub.
COORDINATE_DECIMALS = 2


class ConfigError(ValueError):
    """Raised when the outdoor service's configuration is missing or invalid."""


@dataclass(frozen=True)
class OutdoorConfig:
    latitude: float
    longitude: float

    @classmethod
    def from_environment(cls, environ: Mapping[str, str]) -> "OutdoorConfig":
        return cls(
            latitude=_coordinate(environ, "OUTDOOR_LATITUDE", 90.0),
            longitude=_coordinate(environ, "OUTDOOR_LONGITUDE", 180.0),
        )


def _coordinate(environ: Mapping[str, str], name: str, limit: float) -> float:
    # Messages name the variable but never echo its value: the location must
    # not end up in logs.
    raw = environ.get(name)
    if raw is None or raw.strip() == "":
        raise ConfigError(f"{name} is not set (decimal degrees, see hub/.env.example)")
    try:
        value = float(raw)
    except ValueError:
        raise ConfigError(f"{name} is not a decimal number (use a '.' as decimal separator)") from None
    if not math.isfinite(value) or abs(value) > limit:
        raise ConfigError(f"{name} must be between -{limit:g} and {limit:g}")
    return round(value, COORDINATE_DECIMALS)
