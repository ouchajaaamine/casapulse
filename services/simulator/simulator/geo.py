import bisect
import json
import math
from dataclasses import dataclass
from pathlib import Path

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def bearing_deg(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    x = math.sin(lon2 - lon1) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


@dataclass(frozen=True)
class Stop:
    name: str
    distance_m: float


class Route:
    """One line in one direction, as a polyline (lon, lat) with its stops."""

    def __init__(self, line, direction, mode, coords, stops):
        points = [tuple(coords[0])]
        for p in coords[1:]:
            if tuple(p) != points[-1]:
                points.append(tuple(p))

        self.line = line
        self.direction = direction
        self.mode = mode
        self.coords = points
        self.cum = [0.0]
        for i in range(1, len(points)):
            self.cum.append(self.cum[-1] + haversine_m(points[i - 1], points[i]))
        self.length_m = self.cum[-1]
        self.stops = sorted(
            (Stop(s["name"], self.project(s["lon"], s["lat"])) for s in stops),
            key=lambda s: s.distance_m,
        )

    def point_at(self, distance_m):
        d = min(max(distance_m, 0.0), self.length_m)
        i = min(bisect.bisect_right(self.cum, d) - 1, len(self.coords) - 2)
        seg = self.cum[i + 1] - self.cum[i]
        t = (d - self.cum[i]) / seg if seg else 0.0
        a, b = self.coords[i], self.coords[i + 1]
        return a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), bearing_deg(a, b)

    def project(self, lon, lat):
        """Distance along the line of the closest point to (lon, lat)."""
        k = math.cos(math.radians(lat))  # local flat-earth approximation
        best_d2, best = math.inf, 0.0
        for i in range(len(self.coords) - 1):
            (ax, ay), (bx, by) = self.coords[i], self.coords[i + 1]
            dx, dy = (bx - ax) * k, by - ay
            px, py = (lon - ax) * k, lat - ay
            seg2 = dx * dx + dy * dy
            t = 0.0 if seg2 == 0 else max(0.0, min(1.0, (px * dx + py * dy) / seg2))
            d2 = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if d2 < best_d2:
                best_d2 = d2
                best = self.cum[i] + t * (self.cum[i + 1] - self.cum[i])
        return best


def load_routes(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    directions = {}
    routes = []
    for feature in data["features"]:
        p = feature["properties"]
        direction = directions.get(p["line"], 0)
        directions[p["line"]] = direction + 1
        routes.append(Route(p["line"], direction, p["mode"], feature["geometry"]["coordinates"], p["stops"]))
    return routes
