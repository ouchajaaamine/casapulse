import { test } from "node:test";
import assert from "node:assert/strict";
import {
  AVG_DWELL_S,
  approaching,
  bearingDeg,
  pointAt,
  positionAt,
  distanceM,
  eta,
  formatDistance,
  formatEta,
  lerpPosition,
  parseNetwork,
  prettyName,
  projectAlong,
  routeOf,
  type LngLat,
  type Vehicle,
} from "./network.ts";

// T1 runs west -> east on latitude 33.5, roughly 930 m between stops
const raw = {
  attribution: "(c) OpenStreetMap contributors",
  features: [
    {
      geometry: { coordinates: [[-7.6, 33.5], [-7.58, 33.5]] as LngLat[] },
      properties: { line: "T1", mode: "tram" as const, from: "A", to: "C", length_m: "1860",
        stops: [{ name: "A", lon: -7.6, lat: 33.5 }, { name: "Place", lon: -7.59, lat: 33.5 }, { name: "C", lon: -7.58, lat: 33.5 }] },
    },
    {
      geometry: { coordinates: [[-7.58, 33.5], [-7.6, 33.5]] as LngLat[] },
      properties: { line: "T1", mode: "tram" as const, from: "C", to: "A", length_m: "1860",
        stops: [{ name: "C", lon: -7.58, lat: 33.5 }, { name: "Place", lon: -7.5901, lat: 33.5002 }, { name: "A", lon: -7.6, lat: 33.5 }] },
    },
    {
      geometry: { coordinates: [[-7.59, 33.4], [-7.59, 33.6]] as LngLat[] },
      properties: { line: "BW1", mode: "bus" as const, from: "N", to: "S", length_m: 22000,
        stops: [{ name: "Place", lon: -7.5899, lat: 33.5001 }, { name: "Place", lon: -7.59, lat: 33.58 }] },
    },
  ],
};

const vehicle = (id: string, direction: number, next_stop: string, lon: number, extra: Partial<Vehicle> = {}): Vehicle => ({
  id, line: "T1", direction, next_stop, lat: 33.5, lon, speed_kmh: 18, heading: 90, state: "MOVING", ts: "", ...extra,
});

test("directions follow feature order and stops get their position on the track", () => {
  const n = parseNetwork(raw);
  assert.deepEqual(n.routes.map((r) => `${r.line}/${r.direction}`), ["T1/0", "T1/1", "BW1/0"]);
  assert.equal(routeOf(n, { line: "T1", direction: 1 })?.to, "A");
  const t1 = n.routes[0];
  assert.equal(t1.stopAlong[0], 0);
  assert.ok(Math.abs(t1.stopAlong[1] - 927) < 5);
  assert.ok(Math.abs(t1.stopAlong[2] - t1.cum.at(-1)!) < 1);
});

test("platforms with the same name close together become one stop", () => {
  const place = parseNetwork(raw).stops.filter((s) => s.name === "Place");
  assert.equal(place.length, 2);
  assert.deepEqual(place[0].lines, ["T1", "BW1"]);
});

test("projectAlong finds the distance on the track", () => {
  const t1 = parseNetwork(raw).routes[0];
  assert.ok(Math.abs(projectAlong(t1, [-7.595, 33.5003]) - 464) < 5);
});

test("eta: distance left on the track divided by speed", () => {
  const n = parseNetwork(raw);
  const e = eta(n, vehicle("T1-01", 0, "Place", -7.595), 20)!;
  assert.ok(Math.abs(e.remainingM - 464) < 5);
  assert.ok(Math.abs(e.seconds - 464 / (18 / 3.6)) < 2);
  assert.ok(Math.abs(e.progress - 0.5) < 0.02);
  assert.equal(e.prevStop, "A");

  // stopped vehicle: use the reference speed of the line
  const stopped = eta(n, vehicle("T1-02", 0, "C", -7.59, { state: "DWELLING", speed_kmh: 0 }), 20)!;
  assert.ok(Math.abs(stopped.seconds - 927 / (20 / 3.6)) < 3);
  assert.equal(stopped.progress, 0);

  assert.equal(eta(n, vehicle("T1-03", 0, "Nowhere", -7.59), 20), null);

  // one station on the way to C: its stop time is added
  const far = eta(n, vehicle("T1-04", 0, "Place", -7.595), 20, "C")!;
  assert.equal(far.stopsAway, 1);
  assert.ok(Math.abs(far.seconds - ((464 + 927) / (18 / 3.6) + AVG_DWELL_S)) < 3);
});

test("approaching sorts by estimated time and skips vehicles that passed the stop", () => {
  const n = parseNetwork(raw);
  const place = n.stops.find((s) => s.name === "Place")!;
  const got = approaching(n, place, [
    vehicle("T1-01", 0, "Place", -7.599),
    vehicle("T1-02", 0, "Place", -7.591),
    vehicle("T1-03", 0, "C", -7.585),
    vehicle("T1-04", 1, "Place", -7.582, { heading: 270 }),
  ], () => 20);
  // T1-04 (other direction, ~750 m away) arrives before T1-01 (~830 m away)
  assert.deepEqual(got.map((x) => x.v.id), ["T1-02", "T1-04", "T1-01"]);
  assert.equal(got[0].e.stopsAway, 0);
});

test("pointAt follows the track and gives its heading", () => {
  const n = parseNetwork(raw);
  const east = n.routes[0];
  const west = n.routes[1];
  const mid = pointAt(east, 927);
  assert.ok(Math.abs(mid.pos[0] - -7.59) < 1e-4);
  assert.ok(Math.abs(mid.bearing - 90) < 1);
  assert.ok(Math.abs(pointAt(west, 400).bearing - 270) < 1);
  assert.deepEqual(positionAt(east, -50), [-7.6, 33.5]);
  assert.deepEqual(positionAt(east, 1e9), [-7.58, 33.5]);

  const bend = parseNetwork({
    attribution: "",
    features: [{
      geometry: { coordinates: [[-7.6, 33.5], [-7.59, 33.5], [-7.59, 33.51]] as LngLat[] },
      properties: { line: "T9", mode: "tram" as const, from: "a", to: "b", length_m: 0, stops: [] },
    }],
  }).routes[0];
  const corner = pointAt(bend, bend.cum[1]);
  assert.ok(corner.bearing > 10 && corner.bearing < 80, `corner heading ${corner.bearing}`);
  assert.ok(Math.abs(bearingDeg([-7.6, 33.5], [-7.6, 33.6])) < 1e-6);
});

test("helpers", () => {
  assert.equal(prettyName("Salmia 2(Terminus)"), "Salmia 2");
  assert.equal(prettyName("Lissasfa Terminus"), "Lissasfa");
  assert.ok(Math.abs(distanceM([-7.6, 33.5], [-7.5, 33.5]) - 9273) < 30);
  assert.deepEqual(lerpPosition([0, 0], [10, 20], 0.5), [5, 10]);
  assert.equal(formatDistance(644), "640 m");
  assert.equal(formatDistance(1234), "1,2 km");
  assert.equal(formatEta(42.4), "42 s");
  assert.equal(formatEta(80), "1 min 20");
  assert.equal(formatEta(725), "12 min");
});
