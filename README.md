# hub

The server side of wakelanaka-airlog: everything that runs on the NAS and
receives data from the sensor nodes (see the `air-node` repo). Deployed via
Docker Compose.

Currently the MQTT broker (Mosquitto), the PostgreSQL/TimescaleDB database,
the collector service, the outdoor weather service and the REST API.

## Setup

Copy `.env.example` to `.env` and fill in real values (not committed - see
`.gitignore`). This holds the TimescaleDB superuser's credentials (used by
the init scripts and for manual work only - no service connects with it),
the collector's and the REST API's own database roles, the
REST API's shared secret, and the outdoor service's database role and
location (see "Outdoor weather" below):

```sh
cp .env.example .env
```

Generate the broker's password file (not committed - see `.gitignore`).
All air-nodes share one `air-nodes` account (see `mosquitto/config/acl.conf` -
it can publish only under the `wakelanaka-airlog/air-node/#` topic prefix,
and read only the command topics `wakelanaka-airlog/air-node/+/command/#`
(e.g. the CO2 calibration command, see `air-node/README.md`), so a
misbehaving node still can't read other nodes' readings. Since the account
is shared, the broker can't stop one node from reading or sending another
room's commands - accepted for a home network):

```sh
docker run -it --rm -v "$(pwd)/mosquitto/config:/mosquitto/config" \
  eclipse-mosquitto:2 mosquitto_passwd -c /mosquitto/config/password_file air-nodes
```

This prompts for a password and writes the hashed credentials - set this
same username/password in every node's `menuconfig` (`MQTT_USERNAME`/
`MQTT_PASSWORD`). Add the `collector` account the same way, without `-c`
(which would overwrite the file) - it's read-only across all node types
(see `acl.conf`):

```sh
docker run -it --rm -v "$(pwd)/mosquitto/config:/mosquitto/config" \
  eclipse-mosquitto:2 mosquitto_passwd /mosquitto/config/password_file collector
```

Set this username/password in the collector's own `.env` (`MQTT_USERNAME`/
`MQTT_PASSWORD`).

Add a `dashboard` account the same way - it reads
`wakelanaka-airlog/air-node/#` (see `acl.conf`) for the Qt6 dashboard's
per-station "online" check and calibration results, and may write only the
command topics `wakelanaka-airlog/air-node/+/command/#` (to trigger a node's
CO2 calibration; see `dashboard/CLAUDE.md`):

```sh
docker run -it --rm -v "$(pwd)/mosquitto/config:/mosquitto/config" \
  eclipse-mosquitto:2 mosquitto_passwd /mosquitto/config/password_file dashboard
```

Set this username/password in the dashboard's own `.env` (`MQTT_USERNAME`/
`MQTT_PASSWORD`).

`mosquitto_passwd` (run via a throwaway root container above) leaves
`password_file` owned by `root` with `600` permissions, which the broker's
internal unprivileged `mosquitto` user can't read - fix this after
(re)generating it, or the broker fails to start ("Unable to open pwfile"):

```sh
docker run --rm --entrypoint chown -v "$(pwd)/mosquitto/config:/mosquitto/config" \
  eclipse-mosquitto:2 mosquitto:mosquitto /mosquitto/config/password_file
docker run --rm --entrypoint chmod -v "$(pwd)/mosquitto/config:/mosquitto/config" \
  eclipse-mosquitto:2 0700 /mosquitto/config/password_file
```

`acl.conf` doesn't need this - Mosquitto only warns about its ownership/
permissions (not yet enforced as of 2.x), and it needs to stay normally
host-editable/git-committable, unlike the gitignored `password_file`.

## Running

```sh
docker compose up -d
```

The broker listens on port 1883. Clients authenticate with a username/
password from the password file above - anonymous connections are
rejected, and `acl.conf` further restricts what each account can do.

TimescaleDB is published on port 5433 of the NAS itself only
(`127.0.0.1:5433`) - not to the network; the services reach it over
compose's internal network. For manual access from another machine use an
SSH tunnel (`ssh -L 5433:127.0.0.1:5433 <nas>`). The schema
(`air_measurements` hypertable), the read-only `restapi` role (from
`RESTAPI_DB_USER`/`RESTAPI_DB_PASSWORD`) and the collector's role (from `COLLECTOR_DB_USER`/`COLLECTOR_DB_PASSWORD`;
it may add and read air readings, nothing else) are created
automatically on first startup from `timescaledb/init/`. If the database volume already existed
before adding `002-restapi-role.sh` (init scripts only run once, against an
empty volume), apply it by hand instead of recreating the volume:

```sh
docker compose exec timescaledb bash /docker-entrypoint-initdb.d/002-restapi-role.sh
```

(`RESTAPI_DB_USER`/`RESTAPI_DB_PASSWORD` are already in the running
container's environment - set via `environment:` in `docker-compose.yml`
from `.env` - so no need to pass them again.)

`001-measurements.sql` is a single init script covering the whole schema
end-state (hypertable, unique `(room, time DESC)` index, compression) - see
`hub/CLAUDE.md` for how it got to that shape.

The REST API listens on port 8000 and serves the latest and historical
`air_measurements` readings to the Qt6 dashboard. Every route except
`/health` requires the `RESTAPI_API_KEY` value from `.env` as an `X-API-Key`
header:

```sh
curl -H "X-API-Key: $RESTAPI_API_KEY" http://localhost:8000/rooms/latest
```

See `restapi/` for the full route list.

### Containers

Collector, REST API and outdoor run as an unprivileged user, on a read-only
filesystem (only an in-memory `/tmp` is writable), without any Linux
capabilities and with `no-new-privileges` (`x-locked-down` in
`docker-compose.yml`). Every container's log is rotated (3 x 10 MB), so logs
can't fill the NAS disk.

## Collector database role (existing databases)

The collector used to connect as the database superuser. It now has its own
role that may only add and read air readings - not change or delete them,
and no other table (`timescaledb/init/005-collector-role.sh`).
A new database gets it automatically; an existing one needs it applied once:

1. Add to `.env` - the name must differ from `POSTGRES_USER` (the script
   refuses the superuser; an older `.env` names the superuser `collector`):

   ```sh
   COLLECTOR_DB_USER=collector_writer
   COLLECTOR_DB_PASSWORD=<a new password>
   ```

   Leave `POSTGRES_USER`/`POSTGRES_PASSWORD` as they are - they name the
   existing superuser.
2. Recreate the database container so it gets `COLLECTOR_DB_*` (data is
   kept), create the role, then restart everything with the new settings:

   ```sh
   docker compose up -d timescaledb
   docker compose exec timescaledb bash /docker-entrypoint-initdb.d/005-collector-role.sh
   docker compose up -d --build
   ```
3. Check: `docker compose logs collector` shows "Connected to broker" and no
   database errors; the next reading shows up in `/rooms/latest`.

The script can be run again, e.g. after changing the password in `.env`.

## Outdoor weather

The `outdoor` service fetches the current outdoor temperature, humidity and
weather from [Open-Meteo](https://open-meteo.com) every 15 minutes (free,
no API key, non-commercial use) and stores it in the `outdoor_measurements`
table. The REST API serves the newest reading at `GET /outdoor/latest`; the
dashboard shows it in its top bar and uses it for its humidity ventilation
advice.

Set the location in `.env`, in decimal degrees with a `.` as separator:

```sh
OUTDOOR_LATITUDE=<latitude>
OUTDOOR_LONGITUDE=<longitude>
OUTDOOR_DB_USER=outdoor
OUTDOOR_DB_PASSWORD=<a new password>
```

The coordinates live only in `.env` (gitignored) - never commit them. The
service rounds them to 2 decimals (~1 km) before each request, never logs
them, and sends a generic `User-Agent`. Its database role may only insert
outdoor readings (`timescaledb/init/004-outdoor-role.sh`).

On a new database volume the table and role are created automatically. For
the **existing** database (init scripts only run on an empty volume), after
`git pull` and editing `.env`:

```sh
# Recreate the database container so it gets OUTDOOR_DB_* (data is kept)
docker compose up -d timescaledb
# Create the table, then the role (both safe to look at first, both in timescaledb/init/)
docker compose exec timescaledb sh -c \
  'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /docker-entrypoint-initdb.d/003-outdoor-measurements.sql'
docker compose exec timescaledb bash /docker-entrypoint-initdb.d/004-outdoor-role.sh
# Start the service and rebuild the REST API
docker compose up -d --build outdoor restapi
```

Check it:

```sh
docker compose logs outdoor          # "Outdoor weather at ... stored"
curl -H "X-API-Key: $RESTAPI_API_KEY" http://localhost:8000/outdoor/latest
```

`004-outdoor-role.sh` (and `002-restapi-role.sh`) can be run again, e.g.
after changing a password in `.env` - a re-run sets the new one.
