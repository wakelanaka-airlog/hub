from datetime import datetime

from pydantic import BaseModel, ConfigDict


class OutdoorReadingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    time: datetime
    temperature_celsius: float
    humidity_percent: float
    weather_code: int
    is_day: bool
