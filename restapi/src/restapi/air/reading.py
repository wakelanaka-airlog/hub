from dataclasses import dataclass
from datetime import datetime


@dataclass
class AirReading:
    room: str
    time: datetime
    co2_ppm: int
    temperature_celsius: float
    humidity_percent: float


@dataclass
class AirHistoryBucket:
    """One time bucket of a room's history: the average plus the true minimum
    and maximum of the raw readings in it, so short peaks survive downsampling."""

    room: str
    time: datetime
    co2_ppm: int
    co2_ppm_min: int
    co2_ppm_max: int
    temperature_celsius: float
    temperature_celsius_min: float
    temperature_celsius_max: float
    humidity_percent: float
    humidity_percent_min: float
    humidity_percent_max: float
    sample_count: int
