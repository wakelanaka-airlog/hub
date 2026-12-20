# hub

The server side of wakelanaka-airlog: everything that runs on the NAS and
receives data from the sensor nodes (see the `air-node` repo). Deployed via
Docker Compose.

Currently the MQTT broker (Mosquitto), the PostgreSQL/TimescaleDB database,
the collector service and the REST API.

## Setup

Copy `.env.example` to `.env` and fill in real values (not committed - see
`.gitignore`). This holds the TimescaleDB credentials, the read-only
`restapi` database role's credentials, and the REST API's shared secret:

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

TimescaleDB listens on port 5432, with credentials from `.env`. The schema
(`air_measurements` hypertable) and the read-only `restapi` role (from
`RESTAPI_DB_USER`/`RESTAPI_DB_PASSWORD`) are created automatically on first
startup from `timescaledb/init/`. If the database volume already existed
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
