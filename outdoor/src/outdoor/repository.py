from typing import Protocol

from outdoor.reading import OutdoorReading


class OutdoorReadingRepository(Protocol):

    def save(self, reading: OutdoorReading) -> None: ...
