import random
from dataclasses import dataclass
from datetime import timezone
from enum import Enum

from .geo import Route

SPEED_KMH = {"tram": 25.0, "bus": 20.0}
DWELL_S = (20, 30)
LAYOVER_S = (60, 120)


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

    def __post_init__(self):
        self.next_stop = self._first_stop_after(self.distance_m)
        self._pick_speed()

    def _pick_speed(self):
        self.speed_mps = SPEED_KMH[self.route.mode] / 3.6 * self.rng.uniform(0.85, 1.15)

    def _first_stop_after(self, d):
        for i, stop in enumerate(self.route.stops):
            if stop.distance_m > d + 1:
                return i
        return len(self.route.stops)

    def _target(self):
        if self.next_stop < len(self.route.stops):
            return self.route.stops[self.next_stop].distance_m
        return self.route.length_m

    def step(self, dt):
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
                    self._pick_speed()
                continue

            to_go = self._target() - self.distance_m
            if self.speed_mps * remaining < to_go:
                self.distance_m += self.speed_mps * remaining
                return

            self.distance_m = self._target()
            remaining -= to_go / self.speed_mps
            if self.next_stop < len(self.route.stops):
                self.next_stop += 1
                self.state, self.wait_s = State.DWELLING, self.rng.uniform(*DWELL_S)
            else:
                self.state, self.wait_s = State.LAYOVER, self.rng.uniform(*LAYOVER_S)

    def to_message(self, now):
        lon, lat, heading = self.route.point_at(self.distance_m)
        stops = self.route.stops
        next_stop = stops[min(self.next_stop, len(stops) - 1)].name if stops else ""
        return {
            "schema_version": 1,
            "vehicle_id": self.vehicle_id,
            "line": self.route.line,
            "direction": self.route.direction,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "speed_kmh": round(self.speed_mps * 3.6, 1) if self.state is State.MOVING else 0.0,
            "heading": round(heading, 1),
            "state": self.state.value,
            "next_stop": next_stop,
            "ts": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }


def build_fleet(routes, per_line, seed=None):
    """per_line vehicles per line, alternating directions and spread along the track."""
    rng = random.Random(seed)
    by_line = {}
    for r in routes:
        by_line.setdefault(r.line, []).append(r)

    fleet = []
    for line, pair in by_line.items():
        if len(pair) != 2:
            raise ValueError(f"{line}: expected 2 directions, got {len(pair)}")
        per_direction = (per_line + 1) // 2
        for k in range(per_line):
            route, opposite = (pair[0], pair[1]) if k % 2 == 0 else (pair[1], pair[0])
            start = (k // 2 + 0.5) / per_direction * route.length_m
            fleet.append(Vehicle(f"{line}-{k + 1:02d}", route, opposite, start, random.Random(rng.random())))
    return fleet
