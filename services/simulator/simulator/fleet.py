import random
from dataclasses import dataclass
from datetime import timezone
from enum import Enum

from . import patterns
from .geo import Route

SPEED_KMH = {"tram": 25.0, "bus": 20.0}
DWELL_S = (20, 30)
LAYOVER_S = (60, 120)

# weekday peak headway in minutes, from the official Casatramway "Fréquences de passage"
# sheets (winter timetable 2026). BW2 drops to 4 min for half an hour; 5 is its usual peak.
HEADWAY_MIN = {"T1": 5, "T2": 6, "T3": 5, "T4": 5, "BW1": 5.5, "BW2": 5}


class State(str, Enum):
    MOVING = "MOVING"
    DWELLING = "DWELLING"  # at a stop
    LAYOVER = "LAYOVER"    # at the terminus, before turning back


@dataclass
class Vehicle:
    vehicle_id: str
    route: Route
    opposite: Route
    distance_m: float
    rng: random.Random
    state: State = State.MOVING
    wait_s: float = 0.0
    speed_mps: float = 0.0
    next_stop: int = 0
    hold_at_m: float | None = None  # unplanned stop ahead (lights, junction)
    hold_s: float = 0.0

    def __post_init__(self):
        self.next_stop = self._first_stop_after(self.distance_m)
        self._pick_speed(None)

    def _pick_speed(self, now):
        base = SPEED_KMH[self.route.mode] / 3.6 * patterns.speed_factor(self.route.mode, now)
        self.speed_mps = base * self.rng.uniform(0.85, 1.15)

    def _maybe_hold(self, now):
        self.hold_at_m = None
        if self.rng.random() < patterns.hold_chance(self.route.mode, now):
            gap = self._target() - self.distance_m
            self.hold_at_m = self.distance_m + gap * self.rng.uniform(0.2, 0.8)
            self.hold_s = self.rng.uniform(*patterns.HOLD_S)

    def _first_stop_after(self, d):
        for i, stop in enumerate(self.route.stops):
            if stop.distance_m > d + 1:
                return i
        return len(self.route.stops)

    def _target(self):
        if self.next_stop < len(self.route.stops):
            return self.route.stops[self.next_stop].distance_m
        return self.route.length_m

    @property
    def held(self):
        return self.hold_at_m is not None and self.distance_m >= self.hold_at_m

    def step(self, dt, now=None):
        """Moves the vehicle dt seconds forward. now (UTC) drives the time-of-day effects."""
        remaining = dt
        while remaining > 0:
            if self.state is not State.MOVING:
                used = min(self.wait_s, remaining)
                self.wait_s -= used
                remaining -= used
                if self.wait_s <= 0:
                    if self.state is State.LAYOVER:
                        self.route, self.opposite = self.opposite, self.route
                        self.distance_m = 0.0
                        self.next_stop = self._first_stop_after(0.0)
                    self.state = State.MOVING
                    self._pick_speed(now)
                    self._maybe_hold(now)
                continue

            if self.held:
                used = min(self.hold_s, remaining)
                self.hold_s -= used
                remaining -= used
                if self.hold_s <= 0:
                    self.hold_at_m = None
                continue

            goal = self._target() if self.hold_at_m is None else min(self._target(), self.hold_at_m)
            to_go = goal - self.distance_m
            if self.speed_mps * remaining < to_go:
                self.distance_m += self.speed_mps * remaining
                return

            self.distance_m = goal
            remaining -= to_go / self.speed_mps
            if self.held:
                continue
            if self.next_stop < len(self.route.stops):
                stop = self.route.stops[self.next_stop]
                self.next_stop += 1
                self.state = State.DWELLING
                self.wait_s = patterns.dwell_s(stop.name, now, self.rng.uniform(*DWELL_S))
            else:
                self.state, self.wait_s = State.LAYOVER, self.rng.uniform(*LAYOVER_S)

    def to_message(self, now):
        lon, lat, heading = self.route.point_at(self.distance_m)
        stops = self.route.stops
        index = min(self.next_stop, len(stops) - 1) if stops else 0
        moving = self.state is State.MOVING and not self.held
        return {
            "schema_version": 2,
            "vehicle_id": self.vehicle_id,
            "line": self.route.line,
            "direction": self.route.direction,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "speed_kmh": round(self.speed_mps * 3.6, 1) if moving else 0.0,
            "heading": round(heading, 1),
            "state": self.state.value,
            "next_stop": stops[index].name if stops else "",
            "ts": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            # position along the track, so the history can tell when a stop was reached
            "distance_m": round(self.distance_m, 1),
            "next_stop_index": index,
            "to_next_stop_m": round(max(0.0, self._target() - self.distance_m), 1),
        }


def round_trip_s(pair):
    """Average time for one vehicle to run both directions, stops and terminus breaks included."""
    total = 0.0
    for r in pair:
        total += r.length_m / (SPEED_KMH[r.mode] / 3.6) + len(r.stops) * sum(DWELL_S) / 2 + sum(LAYOVER_S) / 2
    return total


def vehicles_for_headway(pair, headway_min):
    # a vehicle every headway_min minutes means round trip / headway vehicles on the line
    return max(2, round(round_trip_s(pair) / (headway_min * 60)))


def build_fleet(routes, per_line=None, seed=None):
    """Vehicles alternate directions and are spread along the track.

    per_line: an int for the same count on every line, or None to size each line from HEADWAY_MIN.
    """
    rng = random.Random(seed)
    by_line = {}
    for r in routes:
        by_line.setdefault(r.line, []).append(r)

    fleet = []
    for line, pair in by_line.items():
        if len(pair) != 2:
            raise ValueError(f"{line}: expected 2 directions, got {len(pair)}")
        count = per_line if per_line is not None else vehicles_for_headway(pair, HEADWAY_MIN.get(line, 10))
        per_direction = (count + 1) // 2
        for k in range(count):
            route, opposite = (pair[0], pair[1]) if k % 2 == 0 else (pair[1], pair[0])
            start = (k // 2 + 0.5) / per_direction * route.length_m
            fleet.append(Vehicle(f"{line}-{k + 1:02d}", route, opposite, start, random.Random(rng.random())))
    return fleet
