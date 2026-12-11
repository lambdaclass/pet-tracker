#!/usr/bin/env python3
"""End-to-end collar simulator for the pet-tracker backend.

Registers a device, creates a 150 m safe zone, walks the "pet" out of the
zone and back in, and asserts that ingestion, PostGIS geofencing alerts and
time-series history queries behave as expected.

Uses only the Python 3 standard library. Exits 0 when every check passes and
1 on the first failure.

    python3 scripts/simulate_collar.py --base-url http://localhost:8080 --interval 0
"""

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

ZONE_CENTER = (-34.6037, -58.3816)  # (latitude, longitude), Buenos Aires
ZONE_RADIUS_M = 150.0
STEP_SECONDS = 30

# (latitude offset, longitude offset) in degrees from the zone center, with
# the expected inside/outside result and alert for each point.
ROUTE = [
    # Three points inside (< 150 m from the center).
    ((0.0002, 0.0001), True, None),
    ((0.0004, 0.0003), True, None),
    ((0.0007, 0.0005), True, None),
    # Three points outside (> 250 m from the center).
    ((0.0030, 0.0010), False, "exited_safe_zone"),
    ((0.0040, 0.0020), False, None),
    ((0.0050, 0.0030), False, None),
    # Two points back inside (< 100 m from the center).
    ((0.0006, 0.0002), True, "entered_safe_zone"),
    ((0.0002, 0.0000), True, None),
]


class CheckFailed(Exception):
    """Raised when an expectation about the API is not met."""


def check(condition, message):
    if not condition:
        raise CheckFailed(message)


def haversine_m(a, b):
    """Great-circle distance in metres between two (lat, lng) pairs."""
    lat1, lng1 = map(math.radians, a)
    lat2, lng2 = map(math.radians, b)
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * 6_371_008.8 * math.asin(math.sqrt(h))


def iso(ts):
    return ts.isoformat(timespec="seconds").replace("+00:00", "Z")


class Api:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")

    def request(self, method, path, body=None, query=None):
        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return response.status, decode(response.read())
        except urllib.error.HTTPError as error:
            return error.code, decode(error.read())
        except urllib.error.URLError as error:
            raise CheckFailed(f"{method} {url} failed: {error.reason}") from error

    def expect(self, status, method, path, body=None, query=None):
        actual, payload = self.request(method, path, body=body, query=query)
        check(
            actual == status,
            f"{method} {path}: expected HTTP {status}, got {actual}: {payload}",
        )
        return payload


def decode(raw):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw.decode("utf-8", errors="replace")


def step(message):
    print(f"==> {message}")


def ok(message):
    print(f"    ok  {message}")


def run(args):
    api = Api(args.base_url)
    hardware_id = args.hardware_id or f"sim-collar-{uuid.uuid4().hex[:12]}"

    step("Health check")
    health = api.expect(200, "GET", "/health")
    check(health.get("status") == "ok", f"unexpected health payload: {health}")
    ok(f"status={health['status']} database={health['database']}")

    step(f"Register device {args.device_name!r} ({hardware_id})")
    device = api.expect(
        201,
        "POST",
        "/api/v1/devices",
        body={"name": args.device_name, "hardware_id": hardware_id},
    )
    device_id = device["id"]
    check(device["hardware_id"] == hardware_id, f"unexpected device: {device}")
    ok(f"device id {device_id}")

    step(f"Create a {ZONE_RADIUS_M:.0f} m safe zone around {ZONE_CENTER}")
    zone = api.expect(
        201,
        "POST",
        f"/api/v1/devices/{device_id}/safe-zones",
        body={
            "name": "Home Yard",
            "center_lat": ZONE_CENTER[0],
            "center_lng": ZONE_CENTER[1],
            "radius_m": ZONE_RADIUS_M,
        },
    )
    check(zone["active"] is True, f"zone should be active: {zone}")
    check(
        (zone["center_lat"], zone["center_lng"]) == ZONE_CENTER,
        f"zone center mismatch: {zone}",
    )
    ok(f"safe zone id {zone['id']}")

    step(f"Send {len(ROUTE)} GPS points")
    start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(
        seconds=STEP_SECONDS * (len(ROUTE) + 1)
    )
    sent = []
    for index, ((dlat, dlng), expect_inside, expect_alert) in enumerate(ROUTE):
        lat = round(ZONE_CENTER[0] + dlat, 6)
        lng = round(ZONE_CENTER[1] + dlng, 6)
        local_distance = haversine_m(ZONE_CENTER, (lat, lng))
        recorded_at = iso(start + timedelta(seconds=STEP_SECONDS * index))
        battery = 95 - index

        result = api.expect(
            201,
            "POST",
            "/api/v1/telemetry",
            body={
                "device_id": device_id,
                "recorded_at": recorded_at,
                "latitude": lat,
                "longitude": lng,
                "altitude_m": 25.0,
                "accuracy_m": 4.5,
                "speed_mps": 1.2,
                "battery_pct": battery,
                "signal_rssi": -70 - index,
            },
        )
        sent.append({"recorded_at": recorded_at, "latitude": lat, "longitude": lng})

        statuses = result["geofence_status"]
        check(len(statuses) == 1, f"point {index + 1}: expected 1 zone status, got {statuses}")
        status = statuses[0]
        check(
            status["inside"] is expect_inside,
            f"point {index + 1}: expected inside={expect_inside}, got {status}",
        )
        check(
            abs(status["distance_m"] - local_distance) < 5.0,
            f"point {index + 1}: server distance {status['distance_m']} m differs from "
            f"local estimate {local_distance:.1f} m (lat/lng swapped?)",
        )

        alerts = result["alerts_triggered"]
        if expect_alert is None:
            check(alerts == [], f"point {index + 1}: expected no alerts, got {alerts}")
        else:
            check(
                [a["alert_type"] for a in alerts] == [expect_alert],
                f"point {index + 1}: expected [{expect_alert}], got {alerts}",
            )
        check(
            result["telemetry"]["battery_pct"] == battery,
            f"point {index + 1}: battery not echoed back: {result['telemetry']}",
        )

        label = "inside " if status["inside"] else "outside"
        alert_text = alerts[0]["alert_type"] if alerts else "-"
        ok(
            f"#{index + 1} {recorded_at} {label} {status['distance_m']:>8.2f} m"
            f"  battery={battery:>3}%  alert={alert_text}"
        )
        if args.interval > 0:
            time.sleep(args.interval)

    step("Latest position")
    latest = api.expect(200, "GET", f"/api/v1/devices/{device_id}/latest")["telemetry"]
    final = sent[-1]
    check(
        (latest["latitude"], latest["longitude"]) == (final["latitude"], final["longitude"]),
        f"latest point {latest} does not match final point {final}",
    )
    check(latest["recorded_at"] == final["recorded_at"], f"latest timestamp mismatch: {latest}")
    ok(f"({latest['latitude']}, {latest['longitude']}) at {latest['recorded_at']}")

    step("History")
    history = api.expect(200, "GET", f"/api/v1/devices/{device_id}/history")
    check(history["count"] == len(ROUTE), f"expected {len(ROUTE)} points, got {history['count']}")
    timestamps = [point["recorded_at"] for point in history["points"]]
    check(timestamps == sorted(timestamps), f"history is not chronological: {timestamps}")
    check(
        timestamps == [point["recorded_at"] for point in sent],
        f"history timestamps {timestamps} do not match sent points",
    )
    windowed = api.expect(
        200,
        "GET",
        f"/api/v1/devices/{device_id}/history",
        query={"from": sent[3]["recorded_at"], "to": sent[5]["recorded_at"], "limit": 10},
    )
    check(windowed["count"] == 3, f"expected 3 points in [from, to], got {windowed['count']}")
    ok(f"{history['count']} points in chronological order; from/to window returned 3")

    step("Alerts")
    alerts = api.expect(200, "GET", f"/api/v1/devices/{device_id}/alerts")["alerts"]
    types = [a["alert_type"] for a in alerts]
    check(
        types == ["entered_safe_zone", "exited_safe_zone"],
        f"expected [entered_safe_zone, exited_safe_zone], got {types}",
    )
    for alert in alerts:
        ok(f"{alert['recorded_at']} {alert['alert_type']}: {alert['message']}")

    print(f"\nPASS: all checks succeeded for device {device_id}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://localhost:8080")
    parser.add_argument(
        "--interval",
        type=float,
        default=0.3,
        help="seconds to wait between GPS points (default: 0.3)",
    )
    parser.add_argument("--device-name", default="Luna")
    parser.add_argument(
        "--hardware-id",
        help="collar hardware id (default: a unique generated id)",
    )
    args = parser.parse_args()
    # Keep progress output ordered with the FAIL line on stderr when piped.
    sys.stdout.reconfigure(line_buffering=True)
    try:
        run(args)
    except CheckFailed as failure:
        print(f"\nFAIL: {failure}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
