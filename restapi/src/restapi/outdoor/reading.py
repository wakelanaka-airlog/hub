from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class OutdoorReading:
    time: datetime
    temperature_celsius: float
    humidity_percent: float
    # WMO weather interpretation code, as Open-Meteo reports it.
    weather_code: int
    is_day: bool
