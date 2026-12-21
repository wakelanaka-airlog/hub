from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AirReadingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    room: str
    time: datetime
    co2_ppm: int
    temperature_celsius: float
    humidity_percent: float


class AirHistoryBucketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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
