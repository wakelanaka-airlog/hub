from fastapi import APIRouter, HTTPException

from restapi.outdoor.reading import OutdoorReading
from restapi.outdoor.repository import OutdoorReadingRepository
from restapi.outdoor.schemas import OutdoorReadingResponse


def build_outdoor_router(repository: OutdoorReadingRepository) -> APIRouter:
    router = APIRouter(prefix="/outdoor", tags=["outdoor"])

    @router.get("/latest", response_model=OutdoorReadingResponse)
    def latest() -> OutdoorReading:
        reading = repository.latest()
        if reading is None:
            raise HTTPException(status_code=404, detail="No outdoor readings yet")
        return reading

    return router
