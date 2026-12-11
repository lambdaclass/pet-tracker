# pet-tracker backend (prototype)

Telemetry backend for the pet-tracker GPS collar. It ingests GPS fixes, stores
them in a TimescaleDB hypertable, evaluates circular safe zones with PostGIS,
raises alerts when a pet leaves or re-enters a zone, and serves latest
position, history, and alerts over a JSON API.

- **Language/runtime:** [Gleam](https://gleam.run) on the BEAM (Erlang/OTP 28)
- **HTTP:** `mist` + `wisp`
- **Database:** PostgreSQL 17 + TimescaleDB + PostGIS
  (`timescale/timescaledb-ha:pg17-all`) through `pog`

## Prerequisites

- Docker with Docker Compose v2

No local Gleam or Erlang installation is required: building, testing, and
running all happen in containers. The collar simulator needs `python3`
(standard library only).

## Quickstart

```sh
cd backend
docker compose up --build        # add -d to run in the background
```

On the first start, `db/init/001_schema.sql` creates the schema. When both
services are healthy:

```sh
curl http://localhost:8080/health
# {"status":"ok","database":"connected"}
```

Stop the stack with `docker compose down`, or `docker compose down -v` to also
delete the database volume.

### Configuration

Compose reads these optional variables from the shell or a `backend/.env` file:

| Variable | Default | Purpose |
| --- | --- | --- |
| `API_PORT` | `8080` | Host port for the API |
| `DB_EXTERNAL_PORT` | `5432` | Host port for PostgreSQL |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `pet_tracker` / `pet_tracker_dev` / `pet_tracker` | Database credentials, shared by `db` and `api` |
| `DB_POOL_SIZE` | `10` | Connection pool size |
| `SECRET_KEY_BASE` | insecure development value | Wisp signing key. Set a long random value outside local development |

The API itself reads `PORT`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`,
`DB_PASSWORD`, `DB_POOL_SIZE`, and `SECRET_KEY_BASE`.

## Unit tests

The `test` stage of the Dockerfile checks formatting and runs `gleam test`.
The build fails if either step fails:

```sh
docker build --target test .
```

To iterate faster, mount the source tree into the Gleam image:

```sh
docker run --rm -v "$PWD":/app -w /app ghcr.io/gleam-lang/gleam:v1.15.2-erlang-alpine gleam test
```

## Collar simulator

`scripts/simulate_collar.py` drives a full end-to-end scenario against a
running stack:

1. Checks health.
2. Registers a device (with a unique generated `hardware_id`, so repeated runs work).
3. Creates a 150 m safe zone.
4. Sends 8 GPS points: 3 inside, 3 outside, and 2 back inside.
5. Asserts that geofence status, alerts, the latest position, history, and the alert list are correct.

It exits `0` when every check passes and `1` on the first failure.

```sh
python3 scripts/simulate_collar.py                  # 0.3 s between points
python3 scripts/simulate_collar.py --interval 0     # as fast as possible
python3 scripts/simulate_collar.py --base-url http://localhost:8080 \
  --device-name Luna --hardware-id collar-001
```

## API reference

All responses are JSON. Errors always use the shape `{"error": "message"}`.
Timestamps are RFC 3339 strings and are returned in UTC.

| Method | Path | Success | Errors |
| --- | --- | --- | --- |
| `GET` | `/health` | 200 | 503 if the database is unreachable |
| `POST` | `/api/v1/devices` | 201 | 400, 409 (duplicate `hardware_id`), 415 |
| `GET` | `/api/v1/devices` | 200 | |
| `GET` | `/api/v1/devices/:id` | 200 | 400 (malformed UUID), 404 |
| `DELETE` | `/api/v1/devices/:id` | 204 | 400, 404 |
| `POST` | `/api/v1/devices/:id/safe-zones` | 201 | 400, 404 |
| `GET` | `/api/v1/devices/:id/safe-zones` | 200 | 400, 404 |
| `DELETE` | `/api/v1/devices/:id/safe-zones/:zone_id` | 204 | 400, 404 |
| `POST` | `/api/v1/telemetry` | 201 | 400, 404 (unknown device), 409 (duplicate `recorded_at`) |
| `GET` | `/api/v1/devices/:id/latest` | 200 | 400, 404 (unknown device or no telemetry) |
| `GET` | `/api/v1/devices/:id/history` | 200 | 400, 404 |
| `GET` | `/api/v1/devices/:id/alerts` | 200 | 400, 404 |

A known path called with the wrong method returns `405` with an `allow` header.
Unknown paths return `404`. Request bodies must be sent with
`Content-Type: application/json`.

### Devices

```sh
curl -X POST http://localhost:8080/api/v1/devices \
  -H 'Content-Type: application/json' \
  -d '{"name": "Luna", "hardware_id": "collar-001"}'
# 201 {"id":"6af7...","name":"Luna","hardware_id":"collar-001","created_at":"2026-12-11T21:58:00.123456Z"}

curl http://localhost:8080/api/v1/devices          # {"devices": [...]}, newest first
curl http://localhost:8080/api/v1/devices/$DEVICE_ID
curl -X DELETE http://localhost:8080/api/v1/devices/$DEVICE_ID
```

`name` and `hardware_id` are trimmed and must not be empty. Deleting a device
also deletes its telemetry, safe zones, zone state, and alerts.

### Safe zones

```sh
curl -X POST http://localhost:8080/api/v1/devices/$DEVICE_ID/safe-zones \
  -H 'Content-Type: application/json' \
  -d '{"name": "Home Yard", "center_lat": -34.6037, "center_lng": -58.3816, "radius_m": 150}'
# 201 {"id":"...","device_id":"...","name":"Home Yard","center_lat":-34.6037,
#      "center_lng":-58.3816,"radius_m":150.0,"active":true,"created_at":"..."}

curl http://localhost:8080/api/v1/devices/$DEVICE_ID/safe-zones   # {"safe_zones": [...]}
curl -X DELETE http://localhost:8080/api/v1/devices/$DEVICE_ID/safe-zones/$ZONE_ID
```

Validation rules:

- `center_lat` must be in `[-90, 90]` and `center_lng` in `[-180, 180]`.
- `radius_m` must be in `(0, 100000]` metres.
- Numbers may be sent as JSON integers or floats.

Deleting a zone keeps its past alerts, with `safe_zone_id` set to `null`.

### Telemetry ingestion

```sh
curl -X POST http://localhost:8080/api/v1/telemetry \
  -H 'Content-Type: application/json' \
  -d '{
        "device_id": "'$DEVICE_ID'",
        "recorded_at": "2026-12-11T22:00:25Z",
        "latitude": -34.6007,
        "longitude": -58.3806,
        "altitude_m": 25.0,
        "accuracy_m": 4.5,
        "speed_mps": 1.2,
        "battery_pct": 92,
        "signal_rssi": -73
      }'
```

```json
{
  "telemetry": {
    "device_id": "...", "recorded_at": "2026-12-11T22:00:25Z",
    "received_at": "2026-12-11T22:00:26.101Z", "latitude": -34.6007,
    "longitude": -58.3806, "altitude_m": 25.0, "accuracy_m": 4.5,
    "speed_mps": 1.2, "battery_pct": 92, "signal_rssi": -73
  },
  "geofence_status": [
    {"safe_zone_id": "...", "name": "Home Yard", "inside": false, "distance_m": 345.21}
  ],
  "alerts_triggered": [
    {"id": "...", "device_id": "...", "safe_zone_id": "...", "alert_type": "exited_safe_zone",
     "message": "Luna left safe zone 'Home Yard' (345.2 m from center)",
     "latitude": -34.6007, "longitude": -58.3806,
     "recorded_at": "2026-12-11T22:00:25Z", "created_at": "..."}
  ]
}
```

Required fields:

- `device_id`: a UUID.
- `latitude`: in `[-90, 90]`.
- `longitude`: in `[-180, 180]`.

Optional fields (may be omitted or `null`):

- `recorded_at`: RFC 3339 with a timezone. Defaults to the database clock. It may be at most 5 minutes in the future.
- `altitude_m`
- `accuracy_m` (`>= 0`)
- `speed_mps` (`>= 0`)
- `battery_pct`: an integer in `0..100`.
- `signal_rssi`: an integer that fits in a SMALLINT.

Ingestion runs in a single transaction:

1. Lock the device row (`SELECT ... FOR NO KEY UPDATE`). This serialises
   concurrent pings from the same collar.
2. Insert the point with `ON CONFLICT DO NOTHING`. A duplicate
   `(device_id, recorded_at)` returns `409`, and geofences are not evaluated
   again.
3. Measure the stored point against every active safe zone with
   `ST_DWithin` / `ST_Distance` on `geography` (metres, WGS 84).
4. Compare the result with each zone's last known state in `safe_zone_states`:

   | Prior state | Observation | Effect |
   | --- | --- | --- |
   | none | any | Store the state, no alert |
   | inside | outside, newer | Update the state, `exited_safe_zone` alert |
   | outside | inside, newer | Update the state, `entered_safe_zone` alert |
   | same as observation | newer | Update the timestamp, no alert |
   | any | older than the stored state (late delivery) | Leave the state alone, no alert |

### Latest position, history, and alerts

```sh
curl http://localhost:8080/api/v1/devices/$DEVICE_ID/latest
# {"telemetry": {...}}

curl "http://localhost:8080/api/v1/devices/$DEVICE_ID/history?from=2026-12-11T00:00:00Z&to=2026-12-12T00:00:00Z&limit=1000"
# {"device_id":"...","count":8,"points":[...]}     (oldest first)

curl "http://localhost:8080/api/v1/devices/$DEVICE_ID/alerts?limit=20"
# {"device_id":"...","alerts":[...]}               (newest first)
```

History parameters:

- `from` and `to` are optional, inclusive RFC 3339 bounds. `from` must not be later than `to`.
- `limit` must be in `1..5000` (default `500`).
- Without `from`, history returns the *oldest* matching points first. Pass `from` to page forward.

For alerts, `limit` must be in `1..500` (default `50`).

In query strings, either use the `Z` suffix or percent-encode `+` as `%2B` in
UTC offsets. An unencoded `+` is decoded as a space.

## Schema notes

`db/init/001_schema.sql` is idempotent. It runs automatically only when the
`timescaledb_data` volume is first created. To re-apply it to an existing
database:

```sh
docker compose exec -T db psql -U pet_tracker -d pet_tracker < db/init/001_schema.sql
```

Tables:

- **`devices`**: registered collars. `hardware_id` is unique.
- **`telemetry`**: a TimescaleDB hypertable partitioned by `recorded_at`, with
  primary key `(device_id, recorded_at)`. Each row stores raw `latitude` and
  `longitude` for cheap reads, plus a `GEOGRAPHY(POINT, 4326)` `location` with
  a GiST index for spatial queries. A `(device_id, recorded_at DESC)` index
  serves latest-position and history lookups.
- **`safe_zones`**: circular zones defined by a `GEOGRAPHY` center and
  `radius_m`. There is a GiST index on `center` and a partial index on active
  zones per device.
- **`safe_zone_states`**: the last known inside/outside state per device and
  zone. `updated_at` is the `recorded_at` of the newest point that set it.
- **`alerts`**: boundary crossings, kept when their zone is deleted
  (`safe_zone_id` is set to `NULL`).

PostGIS points are always built as `ST_MakePoint(longitude, latitude)`.

Verify the extensions and the hypertable:

```sh
docker compose exec -T db psql -U pet_tracker -d pet_tracker \
  -c "SELECT hypertable_name FROM timescaledb_information.hypertables;" \
  -c "SELECT extname, extversion FROM pg_extension;"
```

## Project layout

```
backend/
├── Dockerfile                 # builder → test (opt-in) → runtime (erlang:28.4.1-alpine, non-root)
├── docker-compose.yml         # db (TimescaleDB + PostGIS) and api services
├── db/init/001_schema.sql     # idempotent schema
├── scripts/simulate_collar.py # end-to-end simulator
├── src/
│   ├── pet_tracker.gleam      # entrypoint: config, supervision tree (pog pool + mist)
│   └── pet_tracker/
│       ├── config.gleam       # environment variables
│       ├── domain/            # pure types, validation, JSON encoding, geofence state machine
│       ├── db.gleam, db/      # parameterised SQL queries per table
│       ├── ingest.gleam       # transactional telemetry + geofence pipeline
│       ├── web.gleam          # context, middleware, JSON helpers
│       ├── router.gleam       # path/method dispatch
│       └── handlers/          # one module per resource
└── test/                      # gleeunit unit tests
```
