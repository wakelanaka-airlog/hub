import logging
import os
import sys

import psycopg2

from outdoor.config import ConfigError, OutdoorConfig
from outdoor.open_meteo import fetch_current
from outdoor.poller import run_forever
from outdoor.postgres_repository import PostgresOutdoorReadingRepository

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> None:
    try:
        config = OutdoorConfig.from_environment(os.environ)
    except ConfigError as error:
        logger.error("Outdoor service not configured: %s", error)
        sys.exit(1)

    def connect():
        return psycopg2.connect(
            host=os.environ["POSTGRES_HOST"],
            port=os.environ.get("POSTGRES_PORT", "5432"),
            user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            dbname=os.environ["POSTGRES_DB"],
        )

    run_forever(lambda: fetch_current(config), PostgresOutdoorReadingRepository(connect))


if __name__ == "__main__":
    main()
