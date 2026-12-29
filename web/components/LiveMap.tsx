"use client";

import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import {
  LINE_COLORS,
  LINES,
  distanceM,
  pointAt,
  projectAlong,
  routeOf,
  type LngLat,
  type Network,
  type Route,
  type Vehicle,
} from "@/lib/network";
import {
  GLYPHS,
  LANDMARK_KINDS,
  landmarkSvg,
  loadSvg,
  pointerSvg,
  puckSvg,
  vehicleSvg,
  type VehicleKind,
} from "@/lib/icons";
import { STYLE_URL, applyTheme } from "@/lib/mapTheme";

// copied to public/ by "npm run worker": bundlers don't ship maplibre's worker file
maplibregl.setWorkerUrl("/maplibre-gl-worker.mjs");

export type Landmark = { name: string; kind: string; lon: number; lat: number };
export type Selection =
  | { kind: "vehicle"; id: string }
  | { kind: "stop"; key: string }
  | { kind: "landmark"; name: string }
  | null;

type Props = {
  network: Network;
  landmarks: Landmark[];
  vehicles: Map<string, Vehicle>;
  hidden: Set<string>;
  focus: string | null;
  selection: Selection;
  follow: boolean;
  onSelect: (s: Selection) => void;
  onUserMove: () => void;
};

type Expr = maplibregl.ExpressionSpecification;
type Track = {
  v: Vehicle;
  route?: Route;
  fromAlong: number;
  toAlong: number;
  t0: number;
  dur: number;
  pos: LngLat;
  bearing: number;
  along: number;
};
type VehicleFeature = {
  type: "Feature";
  properties: { id: string; line: string; kind: VehicleKind; st: "m" | "s"; bearing: number };
  geometry: { type: "Point"; coordinates: LngLat };
};

const BELOW_LABELS = "waterway_line_label";
const FONT = ["Noto Sans Regular"];
const FONT_BOLD = ["Noto Sans Bold"];
const VEHICLE_LAYERS = ["veh-compact", "veh-detail"];
const MOVING_ONLY = ["==", ["get", "st"], "m"] as unknown as maplibregl.ExpressionSpecification;
const CLICKABLE = [...VEHICLE_LAYERS, "stop-dot", "stop-hub", "landmark-major", "landmark-minor"];
const MAJOR_LANDMARKS = ["mosque", "stadium", "tower", "mall", "station"];
const DETAIL_ZOOM = 15;
const PITCH_3D = 58;
const INTRO_PITCH = 42;
const INTRO_BEARING = -14;

const kindOf = (line: string): VehicleKind => (line.startsWith("BW") ? "bus" : "tram");
const lineColor = ["match", ["get", "line"], ...LINES.flatMap((l) => [l, LINE_COLORS[l]]), "#475569"] as unknown as Expr;
const byZoom = (...stops: number[]) => ["interpolate", ["linear"], ["zoom"], ...stops] as unknown as Expr;
const asExpr = (e: unknown) => e as Expr;

const ROUTE_FILTERS: Record<string, Expr> = {
  "route-shadow": asExpr(["all"]),
  "route-casing": asExpr(["all"]),
  "route-core": asExpr(["all"]),
  "route-bus-center": asExpr(["==", ["get", "mode"], "bus"]),
};

function networkBounds(network: Network): maplibregl.LngLatBounds {
  const b = new maplibregl.LngLatBounds();
  for (const r of network.routes) for (const c of r.coordinates) b.extend(c);
  return b;
}

function framePadding() {
  return window.innerWidth > 760
    ? { top: 60, bottom: 60, left: 360, right: 80 }
    : { top: 110, bottom: 40, left: 16, right: 16 };
}

async function loadImages(map: maplibregl.Map) {
  const jobs: Promise<void>[] = [];
  const add = (name: string, markup: string) =>
    jobs.push(
      loadSvg(markup).then((img) => {
        if (!map.hasImage(name)) map.addImage(name, img, { pixelRatio: 2 });
      }),
    );
  for (const line of LINES) {
    const color = LINE_COLORS[line];
    add(`p-${line}`, pointerSvg(color));
    for (const moving of [true, false]) {
      const st = moving ? "m" : "s";
      add(`c-${line}-${st}`, puckSvg(line, color, moving));
      add(`d-${line}-${st}`, vehicleSvg(kindOf(line), color, moving, true));
    }
  }
  for (const kind of LANDMARK_KINDS) {
    jobs.push(
      loadSvg(landmarkSvg(kind)).then((img) => {
        if (!map.hasImage(`lm-${kind}`)) map.addImage(`lm-${kind}`, img, { pixelRatio: 2 });
      }),
    );
  }
  await Promise.all(jobs);
}

function addLayers(map: maplibregl.Map, network: Network, landmarks: Landmark[]) {
  map.addSource("routes", {
    type: "geojson",
    attribution: "Lignes et monuments © OpenStreetMap contributors (ODbL)",
    data: {
      type: "FeatureCollection",
      features: network.routes.map((r) => ({
        type: "Feature",
        properties: { line: r.line, mode: r.mode },
        geometry: { type: "LineString", coordinates: r.coordinates },
      })),
    },
  });

  // each direction sits on its own side of the centreline, like real double track
  const offset = byZoom(11, 0.9, 14, 2, 17, 5);
  const core = byZoom(10, 2, 13, 3, 16, 5.5, 18, 9);
  const round = { "line-join": "round", "line-cap": "round" } as const;
  map.addLayer(
    {
      id: "route-shadow",
      type: "line",
      source: "routes",
      layout: round,
      paint: {
        "line-color": "#0b1220",
        "line-opacity": 0.16,
        "line-width": byZoom(10, 6, 16, 14),
        "line-blur": byZoom(10, 3, 16, 7),
        "line-offset": offset,
        "line-translate": [0, 1.5],
      },
    },
    BELOW_LABELS,
  );
  map.addLayer(
    {
      id: "route-casing",
      type: "line",
      source: "routes",
      layout: round,
      paint: { "line-color": "#ffffff", "line-width": byZoom(10, 3.6, 13, 5, 16, 8.5, 18, 13), "line-offset": offset },
    },
    BELOW_LABELS,
  );
  map.addLayer(
    {
      id: "route-core",
      type: "line",
      source: "routes",
      layout: round,
      paint: { "line-color": lineColor, "line-width": core, "line-offset": offset },
    },
    BELOW_LABELS,
  );
  // busway: a thin white centre dash sets it apart from tram track
  map.addLayer(
    {
      id: "route-bus-center",
      type: "line",
      source: "routes",
      minzoom: 12,
      filter: ROUTE_FILTERS["route-bus-center"],
      paint: {
        "line-color": "#ffffff",
        "line-width": byZoom(12, 0.8, 16, 1.6),
        "line-dasharray": [2.5, 2.5],
        "line-offset": offset,
        "line-opacity": 0.9,
      },
    },
    BELOW_LABELS,
  );

  map.addSource("stops", {
    type: "geojson",
    data: {
      type: "FeatureCollection",
      features: network.stops.map((s) => ({
        type: "Feature",
        properties: {
          key: s.key,
          name: s.name.replace(/\s*\(terminus\)\s*/i, "").replace(/\s+terminus$/i, ""),
          color: LINE_COLORS[s.lines[0]],
          hub: s.lines.length > 1,
          ...Object.fromEntries(s.lines.map((l) => [`has_${l}`, true])),
        },
        geometry: { type: "Point", coordinates: [s.lon, s.lat] },
      })),
    },
  });
  map.addLayer({
    id: "stop-dot",
    type: "circle",
    source: "stops",
    minzoom: 12,
    filter: ["!", ["get", "hub"]],
    paint: {
      "circle-radius": byZoom(12, 2.4, 15, 4.2, 18, 7),
      "circle-color": "#ffffff",
      "circle-stroke-color": ["get", "color"],
      "circle-stroke-width": byZoom(12, 1.4, 16, 2.6),
    },
  });
  // interchanges: bigger white node with a dark ring
  map.addLayer({
    id: "stop-hub",
    type: "circle",
    source: "stops",
    minzoom: 10.5,
    filter: ["get", "hub"],
    paint: {
      "circle-radius": byZoom(11, 3, 15, 6.2, 18, 9.5),
      "circle-color": "#ffffff",
      "circle-stroke-color": "#1d2433",
      "circle-stroke-width": byZoom(11, 1.6, 16, 3),
    },
  });
  map.addLayer({
    id: "stop-label",
    type: "symbol",
    source: "stops",
    minzoom: 14.5,
    layout: {
      "text-field": ["get", "name"],
      "text-font": ["case", ["get", "hub"], ["literal", FONT_BOLD], ["literal", FONT]],
      "text-size": byZoom(14.5, 11, 18, 13),
      "text-variable-anchor": ["top", "bottom", "right", "left"],
      "text-radial-offset": 0.9,
      "text-optional": true,
      "symbol-sort-key": ["case", ["get", "hub"], 0, 1],
    },
    paint: { "text-color": "#1f2633", "text-halo-color": "#fbf8f1", "text-halo-width": 1.8 },
  });

  map.addSource("landmarks", {
    type: "geojson",
    data: {
      type: "FeatureCollection",
      features: landmarks.map((l) => ({
        type: "Feature",
        properties: { name: l.name, kind: l.kind, major: MAJOR_LANDMARKS.includes(l.kind) },
        geometry: { type: "Point", coordinates: [l.lon, l.lat] },
      })),
    },
  });
  const landmarkLayout = (size: Expr) =>
    ({
      "icon-image": ["concat", "lm-", ["get", "kind"]],
      "icon-size": size,
      "icon-anchor": "center",
      "text-field": ["get", "name"],
      "text-font": FONT_BOLD,
      "text-size": byZoom(11.5, 11, 16, 13.5),
      "text-variable-anchor": ["left", "right", "top", "bottom"],
      "text-radial-offset": 1.55,
      "text-justify": "auto",
      "text-optional": true,
      "text-max-width": 9,
    }) as maplibregl.SymbolLayerSpecification["layout"];
  const landmarkPaint = { "text-color": "#1b2230", "text-halo-color": "rgba(251,248,241,0.95)", "text-halo-width": 1.8 };
  map.addLayer({
    id: "landmark-major",
    type: "symbol",
    source: "landmarks",
    minzoom: 10.8,
    filter: ["get", "major"],
    layout: landmarkLayout(byZoom(10.8, 0.5, 14, 0.68, 17, 0.88)),
    paint: landmarkPaint,
  });
  map.addLayer({
    id: "landmark-minor",
    type: "symbol",
    source: "landmarks",
    minzoom: 13.2,
    filter: ["!", ["get", "major"]],
    layout: landmarkLayout(byZoom(13.2, 0.5, 15, 0.62, 17, 0.8)),
    paint: landmarkPaint,
  });
  map.addLayer({
    id: "landmark-hover",
    type: "symbol",
    source: "landmarks",
    filter: ["==", ["get", "name"], ""],
    layout: {
      ...landmarkLayout(byZoom(11.5, 0.66, 14, 0.82, 17, 1)),
      "icon-allow-overlap": true,
      "text-allow-overlap": true,
    },
    paint: landmarkPaint,
  });

  map.addSource("vehicles", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  map.addLayer({
    id: "veh-selected",
    type: "circle",
    source: "vehicles",
    filter: ["==", ["get", "id"], ""],
    paint: {
      "circle-radius": 18,
      "circle-color": lineColor,
      "circle-opacity": 0.16,
      "circle-stroke-color": lineColor,
      "circle-stroke-width": 1.6,
      "circle-pitch-alignment": "map",
    },
  });
  const vehicleLayout = (prefix: string, size: Expr) =>
    ({
      "icon-image": ["concat", prefix, ["get", "line"], "-", ["get", "st"]],
      "icon-size": size,
      "icon-rotate": ["get", "bearing"],
      "icon-rotation-alignment": "map",
      "icon-pitch-alignment": "map",
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
      "symbol-sort-key": ["case", ["==", ["get", "st"], "m"], 1, 0],
    }) as maplibregl.SymbolLayerSpecification["layout"];
  const puckSize = byZoom(9, 0.6, 12, 0.78, 15, 0.95);
  map.addLayer({
    id: "veh-pointer",
    type: "symbol",
    source: "vehicles",
    maxzoom: DETAIL_ZOOM,
    filter: MOVING_ONLY,
    layout: {
      ...vehicleLayout("p-", puckSize),
      "icon-image": ["concat", "p-", ["get", "line"]],
    },
  });
  map.addLayer({
    id: "veh-compact",
    type: "symbol",
    source: "vehicles",
    maxzoom: DETAIL_ZOOM,
    layout: {
      ...vehicleLayout("c-", puckSize),
      "icon-rotate": 0,
      "icon-rotation-alignment": "viewport",
      "icon-pitch-alignment": "viewport",
    },
  });
  map.addLayer({
    id: "veh-detail",
    type: "symbol",
    source: "vehicles",
    minzoom: DETAIL_ZOOM,
    layout: vehicleLayout("d-", ["interpolate", ["exponential", 2], ["zoom"], 15, 0.5, 16, 0.72, 17, 1.05, 18, 1.6] as unknown as Expr),
  });
  map.addLayer({
    id: "veh-label",
    type: "symbol",
    source: "vehicles",
    minzoom: 16,
    layout: {
      "text-field": ["get", "id"],
      "text-font": FONT_BOLD,
      "text-size": 10.5,
      "text-variable-anchor": ["left", "right"],
      "text-radial-offset": 2.2,
      "text-allow-overlap": false,
    },
    paint: { "text-color": "#1b2230", "text-halo-color": "#ffffff", "text-halo-width": 1.6 },
  });
}

function applyLineState(map: maplibregl.Map, hidden: Set<string>, focus: string | null) {
  const visible = LINES.filter((l) => !hidden.has(l));
  const onVisible = asExpr(["in", ["get", "line"], ["literal", visible]]);
  const stopVisible = asExpr(["any", ...visible.map((l) => ["==", ["get", `has_${l}`], true])]);
  for (const [id, base] of Object.entries(ROUTE_FILTERS)) map.setFilter(id, asExpr(["all", base, onVisible]));
  for (const id of [...VEHICLE_LAYERS, "veh-label"]) map.setFilter(id, onVisible);
  map.setFilter("veh-pointer", asExpr(["all", MOVING_ONLY, onVisible]));
  map.setPaintProperty("veh-pointer", "icon-opacity", focus ? asExpr(["case", ["==", ["get", "line"], focus], 1, 0.3]) : 1);
  map.setFilter("stop-dot", asExpr(["all", ["!", ["get", "hub"]], stopVisible]));
  map.setFilter("stop-hub", asExpr(["all", ["get", "hub"], stopVisible]));
  map.setFilter("stop-label", stopVisible);

  const dim = (on: number, off: number) => (focus ? asExpr(["case", ["==", ["get", "line"], focus], on, off]) : on);
  map.setPaintProperty("route-core", "line-opacity", dim(1, 0.22));
  map.setPaintProperty("route-casing", "line-opacity", dim(1, 0.35));
  map.setPaintProperty("route-shadow", "line-opacity", dim(0.16, 0.04));
  map.setPaintProperty("route-bus-center", "line-opacity", dim(0.9, 0.2));
  for (const id of VEHICLE_LAYERS) map.setPaintProperty(id, "icon-opacity", dim(1, 0.3));
}

function Glyph({ d }: { d: string }) {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden>
      <path d={d} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function LiveMap(props: Props) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const ready = useRef(false);
  const tracks = useRef(new Map<string, Track>());
  const latest = useRef(props);
  latest.current = props;
  const [is3d, setIs3d] = useState(false);

  useEffect(() => {
    const bounds = networkBounds(props.network);
    const map = new maplibregl.Map({
      container: container.current!,
      style: STYLE_URL,
      bounds,
      fitBoundsOptions: { padding: framePadding() },
      maxPitch: 70,
      attributionControl: { compact: true },
      fadeDuration: 200,
    });
    mapRef.current = map;
    if (process.env.NODE_ENV === "development") (window as unknown as { __map: maplibregl.Map }).__map = map;

    // style.load fires once the style is parsed; "load" would also wait for every first tile
    map.once("style.load", async () => {
      applyTheme(map);
      await loadImages(map);
      if (!mapRef.current) return;
      addLayers(map, props.network, latest.current.landmarks);
      ready.current = true;
      applyLineState(map, latest.current.hidden, latest.current.focus);
      // fly in to a gently tilted view of the whole network
      const cam = map.cameraForBounds(bounds, { padding: framePadding() });
      map.easeTo({
        center: bounds.getCenter(),
        zoom: (cam?.zoom ?? 12) + 0.55,
        pitch: INTRO_PITCH,
        bearing: INTRO_BEARING,
        padding: framePadding(),
        duration: 2600,
        easing: (t) => 1 - Math.pow(1 - t, 3),
      });
    });

    const pick = (point: maplibregl.Point) => {
      const box: [maplibregl.PointLike, maplibregl.PointLike] = [
        [point.x - 12, point.y - 12],
        [point.x + 12, point.y + 12],
      ];
      const layers = CLICKABLE.filter((id) => map.getLayer(id));
      const hits = map.queryRenderedFeatures(box, { layers });
      return (
        hits.find((f) => VEHICLE_LAYERS.includes(f.layer.id)) ??
        hits.find((f) => f.layer.id.startsWith("stop")) ??
        hits[0]
      );
    };

    map.on("click", (e) => {
      if (!ready.current) return;
      const hit = pick(e.point);
      if (!hit) return latest.current.onSelect(null);
      const id = hit.layer.id;
      if (id.startsWith("stop")) latest.current.onSelect({ kind: "stop", key: String(hit.properties.key) });
      else if (id.startsWith("landmark")) latest.current.onSelect({ kind: "landmark", name: String(hit.properties.name) });
      else latest.current.onSelect({ kind: "vehicle", id: String(hit.properties.id) });
    });

    let hovered = "";
    map.on("mousemove", (e) => {
      if (!ready.current) return;
      const hit = pick(e.point);
      map.getCanvas().style.cursor = hit ? "pointer" : "";
      const name = hit?.layer.id.startsWith("landmark") ? String(hit.properties.name) : "";
      if (name !== hovered) {
        hovered = name;
        map.setFilter("landmark-hover", ["==", ["get", "name"], name]);
      }
    });
    map.on("dragstart", () => latest.current.onUserMove());

    let frame = 0;
    let lastPush = 0;
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      if (!ready.current || now - lastPush < 16) return;
      lastPush = now;

      const features: VehicleFeature[] = [];
      for (const t of tracks.current.values()) {
        const k = Math.min(1, Math.max(0, (now - t.t0) / t.dur));
        if (t.route) {
          t.along = t.fromAlong + (t.toAlong - t.fromAlong) * k;
          const p = pointAt(t.route, t.along);
          t.pos = p.pos;
          if (t.toAlong !== t.fromAlong || t.v.state === "MOVING") t.bearing = p.bearing;
        }
        features.push({
          type: "Feature",
          properties: {
            id: t.v.id,
            line: t.v.line,
            kind: kindOf(t.v.line),
            st: t.v.state === "MOVING" ? "m" : "s",
            bearing: t.bearing,
          },
          geometry: { type: "Point", coordinates: t.pos },
        });
      }
      (map.getSource("vehicles") as maplibregl.GeoJSONSource).setData({ type: "FeatureCollection", features });

      const sel = latest.current.selection;
      if (sel?.kind === "vehicle") {
        const w = 0.5 + 0.5 * Math.sin(now / 360);
        const base = map.getZoom() >= DETAIL_ZOOM ? 26 : 17;
        map.setPaintProperty("veh-selected", "circle-radius", base + 6 * w);
        map.setPaintProperty("veh-selected", "circle-opacity", 0.2 - 0.12 * w);
        const t = tracks.current.get(sel.id);
        if (t && latest.current.follow && !map.isMoving()) map.setCenter(t.pos);
      }
    };
    frame = requestAnimationFrame(tick);

    return () => {
      cancelAnimationFrame(frame);
      ready.current = false;
      mapRef.current = null;
      map.remove();
    };
    // built once; later prop changes are pushed by the effects below
  }, []);

  // new positions arrive every ~5 s: glide along the track from where the marker is now
  useEffect(() => {
    const now = performance.now();
    const all = tracks.current;
    for (const v of props.vehicles.values()) {
      const here: LngLat = [v.lon, v.lat];
      const route = routeOf(props.network, v);
      const cur = all.get(v.id);
      if (cur && cur.v.ts === v.ts) continue;

      const snap = (): Track => {
        const along = route ? projectAlong(route, here) : 0;
        const p = route ? pointAt(route, along) : { pos: here, bearing: v.heading };
        return { v, route, fromAlong: along, toAlong: along, along, t0: now, dur: 1, pos: p.pos, bearing: p.bearing };
      };

      if (!cur || !route || cur.route !== route || distanceM(cur.pos, here) > 900) {
        all.set(v.id, snap());
        continue;
      }
      const target = projectAlong(route, here, cur.along - 60, cur.along + 1200);
      if (target < cur.along - 25) {
        all.set(v.id, snap());
        continue;
      }
      const gap = Date.parse(v.ts) - Date.parse(cur.v.ts);
      all.set(v.id, {
        ...cur,
        v,
        fromAlong: cur.along,
        toAlong: target,
        t0: now,
        dur: Math.min(8000, Math.max(1000, gap)),
      });
    }
    for (const id of [...all.keys()]) if (!props.vehicles.has(id)) all.delete(id);
  }, [props.vehicles, props.network]);

  useEffect(() => {
    const map = mapRef.current;
    if (map && ready.current) applyLineState(map, props.hidden, props.focus);
  }, [props.hidden, props.focus]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready.current) return;
    const sel = props.selection;
    map.setFilter("veh-selected", ["==", ["get", "id"], sel?.kind === "vehicle" ? sel.id : ""]);
    const ease = (center: LngLat, zoom: number) =>
      map.easeTo({ center, zoom: Math.max(map.getZoom(), zoom), duration: 1100, easing: (t) => 1 - Math.pow(1 - t, 3) });
    if (sel?.kind === "vehicle") {
      const t = tracks.current.get(sel.id);
      if (t) ease(t.pos, 15.5);
    } else if (sel?.kind === "stop") {
      const s = props.network.stops.find((x) => x.key === sel.key);
      if (s) ease([s.lon, s.lat], 15.5);
    } else if (sel?.kind === "landmark") {
      const l = props.landmarks.find((x) => x.name === sel.name);
      if (l) ease([l.lon, l.lat], 15);
    }
  }, [props.selection, props.network, props.landmarks]);

  const toggle3d = () => {
    const map = mapRef.current;
    if (!map || !ready.current) return;
    const next = !is3d;
    setIs3d(next);
    map.easeTo({
      pitch: next ? PITCH_3D : 0,
      bearing: next ? -20 : 0,
      zoom: next ? Math.max(map.getZoom(), 15.2) : map.getZoom(),
      duration: 1100,
    });
  };

  const overview = () => {
    const map = mapRef.current;
    if (!map) return;
    const bounds = networkBounds(props.network);
    const cam = map.cameraForBounds(bounds, { padding: framePadding() });
    map.easeTo({
      center: bounds.getCenter(),
      zoom: (cam?.zoom ?? 12) + 0.55,
      pitch: INTRO_PITCH,
      bearing: INTRO_BEARING,
      padding: framePadding(),
      duration: 1200,
    });
    setIs3d(false);
  };

  return (
    <>
      <div ref={container} className="map" />
      <div className="map-controls">
        <div className="ctrl-group">
          <button onClick={() => mapRef.current?.zoomIn()} aria-label="Zoomer">
            <Glyph d={GLYPHS.plus} />
          </button>
          <button onClick={() => mapRef.current?.zoomOut()} aria-label="Dézoomer">
            <Glyph d={GLYPHS.minus} />
          </button>
        </div>
        <button className={`ctrl-single ctrl-3d${is3d ? " on" : ""}`} onClick={toggle3d} aria-pressed={is3d}>
          3D
        </button>
        <button className="ctrl-single" onClick={overview} aria-label="Voir tout le réseau">
          <Glyph d={GLYPHS.frame} />
        </button>
      </div>
    </>
  );
}
