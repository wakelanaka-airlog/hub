from typing import Protocol

from restapi.outdoor.reading import OutdoorReading


class OutdoorReadingRepository(Protocol):

    def latest(self) -> OutdoorReading | None: ...
