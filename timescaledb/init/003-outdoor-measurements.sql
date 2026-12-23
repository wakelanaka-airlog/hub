-- Outdoor weather fetched from Open-Meteo by the outdoor service, one row per
-- 15-minute update. A table of its own: air_measurements requires CO2 and
-- only accepts the SCD41's -10..60 C.
CREATE EXTENSION IF NOT EXISTS timescaledb;

CREATE TABLE outdoor_measurements (
    time TIMESTAMPTZ NOT NULL,
    -- Plausible near-surface air temperatures; the parser uses the same range.
    temperature_celsius REAL NOT NULL CHECK (temperature_celsius BETWEEN -80 AND 60),
    humidity_percent REAL NOT NULL CHECK (humidity_percent BETWEEN 0 AND 100),
    -- WMO weather interpretation code (0 clear sky ... 99 thunderstorm with hail).
    weather_code SMALLINT NOT NULL CHECK (weather_code BETWEEN 0 AND 99),
    is_day BOOLEAN NOT NULL
);

SELECT create_hypertable('outdoor_measurements', 'time');

-- The service stores Open-Meteo's current values every poll; they only change
-- every 15 min, so the insert is ON CONFLICT (time) DO NOTHING.
CREATE UNIQUE INDEX ON outdoor_measurements (time DESC);
