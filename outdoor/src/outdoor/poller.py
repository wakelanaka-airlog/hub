import logging
import time
from collections.abc import Callable

from outdoor.reading import OutdoorReading
from outdoor.repository import OutdoorReadingRepository

logger = logging.getLogger(__name__)

# Open-Meteo updates its current values every 15 minutes.
POLL_INTERVAL_SECONDS = 15 * 60


def poll_once(fetch: Callable[[], OutdoorReading], repository: OutdoorReadingRepository) -> bool:
    """Fetches and stores one reading; failures are logged, the next poll
    simply tries again."""
    try:
        reading = fetch()
    except Exception as error:  # network, HTTP or parse - all retried next poll
        logger.warning("Fetching outdoor weather failed: %s", error)
        return False
    try:
        repository.save(reading)
    except Exception as error:
        logger.warning("Saving outdoor weather failed: %s", error)
        return False
    logger.info("Outdoor weather at %s stored", reading.time.isoformat())
    return True


def run_forever(
    fetch: Callable[[], OutdoorReading],
    repository: OutdoorReadingRepository,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    while True:
        poll_once(fetch, repository)
        sleep(POLL_INTERVAL_SECONDS)
