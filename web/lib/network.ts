export type VehicleState = "MOVING" | "DWELLING" | "LAYOVER";

export type Vehicle = {
  id: string;
  line: string;
  direction: number;
  lat: number;
  lon: number;
  speed_kmh: number;
  heading: number;
  state: VehicleState;
  next_stop: string;
  ts: string;
};

export type LngLat = [number, number];

export type Route = {
  line: string;
  direction: number;
  mode: "tram" | "bus";
  from: string;
  to: string;
  lengthM: number;
  stopCount: number;
  stopNames: string[];
  stopAlong: number[];
  coordinates: LngLat[];
  cum: number[];
};

export type Stop = {
  key: string;
  name: string;
  lon: number;
  lat: number;
  lines: string[];
};

export type Network = { routes: Route[]; stops: Stop[]; attribution: string };

export const LINES = ["T1", "T2", "T3", "T4", "BW1", "BW2"] as const;

export const LINE_COLORS: Record<string, string> = {
  T1: "#e8364e",
  T2: "#f08c00",
  T3: "#0ca678",
  T4: "#7048e8",
  BW1: "#1c7ed6",
  BW2: "#5c940d",
};

export const STATE_LABELS: Record<VehicleState, string> = {
  MOVING: "En route",
  DWELLING: "À l'arrêt",
  LAYOVER: "Au terminus",
};

export function prettyName(name: string): string {
  return name.replace(/\s*\(terminus\)\s*/i, "").replace(/\s+terminus$/i, "").trim();
}

export function distanceM(a: LngLat, b: LngLat): number {
  const rad = Math.PI / 180;
  const dLat = (b[1] - a[1]) * rad;
  const dLon = (b[0] - a[0]) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[1] * rad) * Math.cos(b[1] * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371000 * Math.asin(Math.sqrt(h));
}

function cumulative(coords: LngLat[]): number[] {
  const cum = [0];
  for (let i = 1; i < coords.length; i++) cum.push(cum[i - 1] + distanceM(coords[i - 1], coords[i]));
  return cum;
}

// distance along the track of the point of the route closest to p, searched between from and to
export function projectAlong(route: Pick<Route, "coordinates" | "cum">, p: LngLat, from = 0, to = Infinity): number {
  const { coordinates: c, cum } = route;
  const ky = 110540;
  const kx = 111320 * Math.cos((p[1] * Math.PI) / 180);
  let best = Infinity;
  let along = from > 0 ? from : 0;
  for (let i = 0; i < c.length - 1; i++) {
    if (cum[i + 1] < from || cum[i] > to) continue;
    const bx = (c[i + 1][0] - c[i][0]) * kx;
    const by = (c[i + 1][1] - c[i][1]) * ky;
    const px = (p[0] - c[i][0]) * kx;
    const py = (p[1] - c[i][1]) * ky;
    const len2 = bx * bx + by * by;
    const t = len2 ? Math.min(1, Math.max(0, (px * bx + py * by) / len2)) : 0;
    const d2 = (px - t * bx) ** 2 + (py - t * by) ** 2;
    if (d2 < best) {
      best = d2;
      along = cum[i] + t * (cum[i + 1] - cum[i]);
    }
  }
  return along;
}

type RawStop = { name: string; lon: number; lat: number };
type RawFeature = {
  geometry: { coordinates: LngLat[] };
  properties: { line: string; mode: "tram" | "bus"; from: string; to: string; length_m: number | string; stops: RawStop[] };
};

// both directions have their own platform: same name within 250 m is one stop on the map
const SAME_STOP_M = 250;

export function parseNetwork(raw: { attribution: string; features: RawFeature[] }): Network {
  const seen: Record<string, number> = {};
  const routes: Route[] = [];
  const stops: Stop[] = [];

  for (const f of raw.features) {
    const p = f.properties;
    const direction = seen[p.line] ?? 0;
    seen[p.line] = direction + 1;
    const coordinates = f.geometry.coordinates;
    const cum = cumulative(coordinates);
    const stopAlong: number[] = [];
    for (const s of p.stops) {
      stopAlong.push(projectAlong({ coordinates, cum }, [s.lon, s.lat], stopAlong.at(-1) ?? 0));
    }
    routes.push({
      line: p.line,
      direction,
      mode: p.mode,
      from: p.from,
      to: p.to,
      lengthM: Number(p.length_m),
      stopCount: p.stops.length,
      stopNames: p.stops.map((s) => s.name),
      stopAlong,
      coordinates,
      cum,
    });

    for (const s of p.stops) {
      const match = stops.find(
        (o) => o.name === s.name && distanceM([o.lon, o.lat], [s.lon, s.lat]) < SAME_STOP_M,
      );
      if (match) {
        if (!match.lines.includes(p.line)) match.lines.push(p.line);
      } else {
        stops.push({ key: `${s.name}@${s.lon.toFixed(4)}`, name: s.name, lon: s.lon, lat: s.lat, lines: [p.line] });
      }
    }
  }
  return { routes, stops, attribution: raw.attribution };
}

export function routeOf(network: Network, v: Pick<Vehicle, "line" | "direction">): Route | undefined {
  return network.routes.find((r) => r.line === v.line && r.direction === v.direction);
}

export type Eta = {
  stopIndex: number;
  stopsAway: number;
  remainingM: number;
  seconds: number;
  // 0..1 between the previous stop and the next one
  progress: number;
  segmentM: number;
  prevStop: string | null;
};

// average time a vehicle stands at each station it passes before the target
export const AVG_DWELL_S = 25;

// simple estimate: distance left on the track / speed + stops on the way (the ML model replaces this in phase 6)
export function eta(network: Network, v: Vehicle, refSpeedKmh: number, stopName = v.next_stop): Eta | null {
  const route = routeOf(network, v);
  if (!route) return null;
  const next = route.stopNames.indexOf(v.next_stop);
  if (next < 0) return null;
  const target = route.stopNames.indexOf(stopName, next);
  if (target < 0) return null;

  const lo = next > 0 ? route.stopAlong[next - 1] : 0;
  const hi = route.stopAlong[next];
  const along = projectAlong(route, [v.lon, v.lat], lo - 30, hi + 30);
  const remainingM = Math.max(0, route.stopAlong[target] - along);
  const speed = v.state === "MOVING" && v.speed_kmh > 3 ? v.speed_kmh : refSpeedKmh;
  return {
    stopIndex: target,
    stopsAway: target - next,
    remainingM,
    seconds: remainingM / (Math.max(speed, 1) / 3.6) + (target - next) * AVG_DWELL_S,
    progress: hi > lo ? Math.min(1, Math.max(0, (along - lo) / (hi - lo))) : 0,
    segmentM: hi - lo,
    prevStop: next > 0 ? route.stopNames[next - 1] : null,
  };
}

// vehicles whose route still has to reach this stop, soonest first
export function approaching(network: Network, stop: Stop, vehicles: Vehicle[], refSpeed: (line: string) => number) {
  const out: { v: Vehicle; e: Eta }[] = [];
  for (const v of vehicles) {
    if (!stop.lines.includes(v.line)) continue;
    const e = eta(network, v, refSpeed(v.line), stop.name);
    if (e) out.push({ v, e });
  }
  return out.sort((a, b) => a.e.seconds - b.e.seconds);
}

export function bearingDeg(a: LngLat, b: LngLat): number {
  const rad = Math.PI / 180;
  const y = Math.sin((b[0] - a[0]) * rad) * Math.cos(b[1] * rad);
  const x =
    Math.cos(a[1] * rad) * Math.sin(b[1] * rad) - Math.sin(a[1] * rad) * Math.cos(b[1] * rad) * Math.cos((b[0] - a[0]) * rad);
  return ((Math.atan2(y, x) / rad) + 360) % 360;
}

export function positionAt(route: Pick<Route, "coordinates" | "cum">, along: number): LngLat {
  const { coordinates: c, cum } = route;
  const d = Math.min(cum[cum.length - 1], Math.max(0, along));
  let lo = 0;
  let hi = cum.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (cum[mid] <= d) lo = mid;
    else hi = mid;
  }
  const seg = cum[hi] - cum[lo];
  return lerpPosition(c[lo], c[hi], seg ? (d - cum[lo]) / seg : 0);
}

// position and heading at a distance along the track; the heading looks a few metres ahead and behind so it turns smoothly
export function pointAt(route: Pick<Route, "coordinates" | "cum">, along: number): { pos: LngLat; bearing: number } {
  return { pos: positionAt(route, along), bearing: bearingDeg(positionAt(route, along - 8), positionAt(route, along + 8)) };
}

export function lerpPosition(from: LngLat, to: LngLat, t: number): LngLat {
  const k = Math.min(1, Math.max(0, t));
  return [from[0] + (to[0] - from[0]) * k, from[1] + (to[1] - from[1]) * k];
}

export function formatDistance(m: number): string {
  if (m < 1000) return `${Math.round(m / 10) * 10} m`;
  return `${(m / 1000).toFixed(1).replace(".", ",")} km`;
}

export function formatAge(seconds: number): string {
  if (seconds < 60) return `${Math.max(0, Math.round(seconds))} s`;
  return `${Math.round(seconds / 60)} min`;
}

export function formatEta(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  if (m >= 10) return `${m} min`;
  return `${m} min ${String(s % 60).padStart(2, "0")}`;
}
