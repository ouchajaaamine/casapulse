"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState, type CSSProperties } from "react";
import {
  LINE_COLORS,
  STATE_LABELS,
  approaching,
  distanceM,
  eta,
  formatAge,
  formatDistance,
  formatEta,
  parseNetwork,
  prettyName,
  routeOf,
  type Eta,
  type Network,
  type Stop,
  type Vehicle,
} from "@/lib/network";
import { GLYPHS, landmarkSvg, svgDataUrl } from "@/lib/icons";
import { useLiveVehicles, type ConnectionStatus } from "@/lib/useLiveVehicles";
import type { Landmark, Selection } from "./LiveMap";

const LiveMap = dynamic(() => import("./LiveMap"), { ssr: false });

const GROUPS = [
  { title: "Tramway", glyph: GLYPHS.tram, lines: ["T1", "T2", "T3", "T4"] },
  { title: "Busway", glyph: GLYPHS.bus, lines: ["BW1", "BW2"] },
];

const KIND_LABELS: Record<string, string> = {
  mosque: "Mosquée",
  stadium: "Stade",
  tower: "Tours",
  mall: "Centre commercial",
  station: "Gare ferroviaire",
  square: "Place",
  park: "Parc",
  church: "Monument",
  lighthouse: "Phare",
  theatre: "Théâtre",
  old_town: "Quartier historique",
};

const tint = (line: string) => ({ "--c": LINE_COLORS[line] ?? "#334155" }) as CSSProperties;

function Glyph({ d, size = 16 }: { d: string; size?: number }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} aria-hidden className="glyph">
      <path d={d} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Mark() {
  // a track bending into a C, with a vehicle on it
  return (
    <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden className="mark">
      <rect width="32" height="32" rx="8" fill="#14213d" />
      <path d="M22.5 9.5A9 9 0 1 0 22.5 22.5" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="22.5" cy="22.5" r="3" fill="#f4b740" />
    </svg>
  );
}

function useNow(ms: number) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(id);
  }, [ms]);
  return now;
}

// the estimate is for the position at v.ts; a moving vehicle keeps eating it until the next update
function liveEta(e: Eta, v: Vehicle, now: number, refKmh: number) {
  const moving = v.state === "MOVING";
  const elapsed = moving ? Math.min(15, Math.max(0, (now - Date.parse(v.ts)) / 1000)) : 0;
  const speed = (moving && v.speed_kmh > 3 ? v.speed_kmh : refKmh) / 3.6;
  const seconds = Math.max(0, e.seconds - elapsed);
  const leftM = Math.max(0, e.remainingM - elapsed * speed);
  const progress = e.segmentM > 0 && e.stopsAway === 0 ? 1 - leftM / e.segmentM : e.progress;
  return { seconds, progress: Math.min(1, Math.max(0, progress)) };
}

function Live({ status, ageS }: { status: ConnectionStatus; ageS: number | null }) {
  let kind = "wait";
  let text = "Connexion";
  if (status === "offline") [kind, text] = ["down", "Hors ligne"];
  else if (status === "live" && ageS !== null && ageS > 20) [kind, text] = ["stale", "Retard"];
  else if (status === "live") [kind, text] = ["live", "Live"];
  return (
    <span className={`live live-${kind}`} title={ageS !== null ? `Dernière position il y a ${formatAge(ageS)}` : ""}>
      <i />
      {text}
    </span>
  );
}

function Close({ onClick }: { onClick: () => void }) {
  return (
    <button className="icon-btn" onClick={onClick} aria-label="Fermer">
      <Glyph d={GLYPHS.close} />
    </button>
  );
}

function VehicleCard(props: {
  network: Network;
  vehicle: Vehicle | undefined;
  id: string;
  now: number;
  refKmh: number;
  follow: boolean;
  onFollow: () => void;
  onClose: () => void;
}) {
  const v = props.vehicle;
  const line = v?.line ?? props.id.split("-")[0];
  const route = v && routeOf(props.network, v);
  const e = v ? eta(props.network, v, props.refKmh) : null;
  const live = v && e ? liveEta(e, v, props.now, props.refKmh) : null;
  const moving = v?.state === "MOVING";
  const bus = route?.mode === "bus";

  return (
    <section className="card" style={tint(line)}>
      <header className="card-head">
        <span className="line-badge lg">{line}</span>
        <div className="card-title">
          <small>
            <Glyph d={bus ? GLYPHS.bus : GLYPHS.tram} size={13} /> {bus ? "Busway" : "Tramway"} · {props.id}
          </small>
          <h3>{route ? prettyName(route.to) : props.id}</h3>
        </div>
        <Close onClick={props.onClose} />
      </header>

      {!v ? (
        <p className="muted">Plus de signal de ce véhicule.</p>
      ) : (
        <>
          <div className="eta-block">
            <div>
              <span className="label">Prochaine station</span>
              <strong className="next-stop">{prettyName(v.next_stop)}</strong>
            </div>
            {live && (
              <div className="eta-value">
                {live.seconds < 5 && moving ? "Arrive" : formatEta(live.seconds)}
                <small>{moving ? "estimé" : "après l'arrêt"}</small>
              </div>
            )}
          </div>

          {e && live && (
            <div className="segment">
              <div className="segment-track">
                <i style={{ width: `${live.progress * 100}%` }} />
              </div>
              <div className="segment-ends">
                <span>{e.prevStop ? prettyName(e.prevStop) : "Départ"}</span>
                <span>{prettyName(v.next_stop)}</span>
              </div>
            </div>
          )}

          <dl className="facts">
            <div>
              <dt>Vitesse</dt>
              <dd>
                {Math.round(v.speed_kmh)} <small>km/h</small>
              </dd>
            </div>
            <div>
              <dt>État</dt>
              <dd className={`state state-${v.state}`}>{STATE_LABELS[v.state]}</dd>
            </div>
            <div>
              <dt>Ligne</dt>
              <dd>{route ? `${prettyName(route.from)} → ${prettyName(route.to)}` : line}</dd>
            </div>
          </dl>

          <button className={`follow${props.follow ? " on" : ""}`} onClick={props.onFollow}>
            <Glyph d={GLYPHS.locate} size={15} />
            {props.follow ? "Suivi en cours" : "Suivre ce véhicule"}
          </button>
        </>
      )}
    </section>
  );
}

function StopCard(props: {
  network: Network;
  stop: Stop;
  vehicles: Vehicle[];
  now: number;
  refKmh: (line: string) => number;
  onPick: (id: string) => void;
  onClose: () => void;
}) {
  const coming = approaching(props.network, props.stop, props.vehicles, props.refKmh).slice(0, 5);
  const hub = props.stop.lines.length > 1;
  return (
    <section className="card" style={tint(props.stop.lines[0])}>
      <header className="card-head">
        <span className={`stop-token${hub ? " hub" : ""}`} />
        <div className="card-title">
          <small>{hub ? "Correspondance" : "Station"}</small>
          <h3>{prettyName(props.stop.name)}</h3>
        </div>
        <Close onClick={props.onClose} />
      </header>
      <div className="line-badges">
        {props.stop.lines.map((l) => (
          <span key={l} className="line-badge" style={tint(l)}>
            {l}
          </span>
        ))}
      </div>

      <span className="label">Prochains passages</span>
      {coming.length === 0 ? (
        <p className="muted">Aucun véhicule en approche.</p>
      ) : (
        <ul className="rows">
          {coming.map(({ v, e }) => {
            const route = routeOf(props.network, v);
            const live = liveEta(e, v, props.now, props.refKmh(v.line));
            return (
              <li key={v.id}>
                <button onClick={() => props.onPick(v.id)} style={tint(v.line)}>
                  <span className="line-badge">{v.line}</span>
                  <span className="row-text">
                    <strong>{route ? prettyName(route.to) : v.id}</strong>
                    <small>{e.stopsAway === 0 ? "prochaine station" : `dans ${e.stopsAway} station${e.stopsAway > 1 ? "s" : ""}`}</small>
                  </span>
                  <span className="row-value">{live.seconds < 5 ? "proche" : formatEta(live.seconds)}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <p className="footnote">Estimation : distance restante sur la ligne ÷ vitesse, plus 25 s par station.</p>
    </section>
  );
}

function LandmarkCard(props: { landmark: Landmark; network: Network; onPickStop: (key: string) => void; onClose: () => void }) {
  const here: [number, number] = [props.landmark.lon, props.landmark.lat];
  const near = props.network.stops
    .map((s) => ({ s, d: distanceM(here, [s.lon, s.lat]) }))
    .filter((x) => x.d < 2000)
    .sort((a, b) => a.d - b.d)
    .slice(0, 4);
  return (
    <section className="card">
      <header className="card-head">
        <img className="landmark-art" src={svgDataUrl(landmarkSvg(props.landmark.kind))} alt="" />
        <div className="card-title">
          <small>{KIND_LABELS[props.landmark.kind] ?? "Lieu"}</small>
          <h3>{props.landmark.name}</h3>
        </div>
        <Close onClick={props.onClose} />
      </header>
      <span className="label">Stations à proximité</span>
      {near.length === 0 ? (
        <p className="muted">Aucune station à moins de 2 km.</p>
      ) : (
        <ul className="rows">
          {near.map(({ s, d }) => (
            <li key={s.key}>
              <button onClick={() => props.onPickStop(s.key)}>
                <span className="line-badges inline">
                  {s.lines.map((l) => (
                    <span key={l} className="line-badge" style={tint(l)}>
                      {l}
                    </span>
                  ))}
                </span>
                <span className="row-text">
                  <strong>{prettyName(s.name)}</strong>
                  <small>à vol d&apos;oiseau</small>
                </span>
                <span className="row-value plain">{formatDistance(d)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function LiveApp() {
  const { vehicles, status } = useLiveVehicles();
  const [network, setNetwork] = useState<Network | null>(null);
  const [landmarks, setLandmarks] = useState<Landmark[] | null>(null);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [focus, setFocus] = useState<string | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [follow, setFollow] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const now = useNow(1000);

  useEffect(() => {
    fetch("/data/lines.geojson")
      .then((r) => r.json())
      .then((raw) => setNetwork(parseNetwork(raw)));
    fetch("/data/landmarks.geojson")
      .then((r) => r.json())
      .then((raw: { features: { properties: { name: string; kind: string }; geometry: { coordinates: [number, number] } }[] }) =>
        setLandmarks(
          raw.features.map((f) => ({
            name: f.properties.name,
            kind: f.properties.kind,
            lon: f.geometry.coordinates[0],
            lat: f.geometry.coordinates[1],
          })),
        ),
      );
  }, []);

  // phones start with the panel folded so the map gets the screen
  useEffect(() => {
    if (window.matchMedia("(max-width: 760px)").matches) setCollapsed(true);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setSelection(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const list = useMemo(() => [...vehicles.values()], [vehicles]);
  const stats = useMemo(() => {
    const moving = list.filter((v) => v.state === "MOVING");
    const perLine: Record<string, number> = {};
    const speedByLine: Record<string, number[]> = {};
    for (const v of list) perLine[v.line] = (perLine[v.line] ?? 0) + 1;
    for (const v of moving) (speedByLine[v.line] ??= []).push(v.speed_kmh);
    const mean = (xs: number[]) => xs.reduce((s, x) => s + x, 0) / xs.length;
    return {
      total: list.length,
      avg: moving.length ? mean(moving.map((v) => v.speed_kmh)) : 0,
      stopped: list.length - moving.length,
      perLine,
      lineSpeed: Object.fromEntries(Object.entries(speedByLine).map(([l, xs]) => [l, mean(xs)])),
      newest: list.reduce((m, v) => Math.max(m, Date.parse(v.ts)), 0) || null,
    };
  }, [list]);
  const refKmh = useCallback((line: string) => stats.lineSpeed[line] || stats.avg || 20, [stats]);

  const select = useCallback((s: Selection) => {
    setSelection(s);
    if (s?.kind !== "vehicle") setFollow(false);
  }, []);
  const stopFollow = useCallback(() => setFollow(false), []);
  const toggle = (line: string) =>
    setHidden((prev) => {
      const next = new Set(prev);
      if (next.has(line)) next.delete(line);
      else next.add(line);
      return next;
    });

  const ageS = stats.newest ? (now - stats.newest) / 1000 : null;
  const stop = selection?.kind === "stop" ? network?.stops.find((s) => s.key === selection.key) : undefined;
  const landmark = selection?.kind === "landmark" ? landmarks?.find((l) => l.name === selection.name) : undefined;
  const selectedVehicle = selection?.kind === "vehicle" ? vehicles.get(selection.id) : undefined;

  return (
    <main className="app">
      {network && landmarks && (
        <LiveMap
          network={network}
          landmarks={landmarks}
          vehicles={vehicles}
          hidden={hidden}
          focus={focus}
          selection={selection}
          follow={follow}
          onSelect={select}
          onUserMove={stopFollow}
        />
      )}

      <aside className={`panel${collapsed ? " collapsed" : ""}`}>
        <header className="brand">
          <Mark />
          <div className="brand-text">
            <h1>CasaPulse</h1>
            <p>Casablanca</p>
          </div>
          <Live status={status} ageS={ageS} />
          <button
            className="icon-btn"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Déplier" : "Replier"}
            aria-expanded={!collapsed}
          >
            <Glyph d={collapsed ? GLYPHS.chevronDown : GLYPHS.chevronUp} />
          </button>
        </header>

        <div className="stats">
          <span>
            <b>{stats.total}</b> actifs
          </span>
          <span>
            <b>{stats.avg ? Math.round(stats.avg) : "–"}</b> km/h moy.
          </span>
          <span>
            <b>{stats.stopped}</b> à l&apos;arrêt
          </span>
        </div>

        {!collapsed && network && (
          <div className="groups">
            {GROUPS.map((g) => (
              <section key={g.title} className="group">
                <h2>
                  <Glyph d={g.glyph} size={14} />
                  {g.title}
                  <span>{g.lines.reduce((n, l) => n + (stats.perLine[l] ?? 0), 0)}</span>
                </h2>
                {g.lines.map((l) => {
                  const r = routeOf(network, { line: l, direction: 0 });
                  const off = hidden.has(l);
                  return (
                    <button
                      key={l}
                      className={`line-row${off ? " off" : ""}`}
                      style={tint(l)}
                      onClick={() => toggle(l)}
                      onMouseEnter={() => setFocus(l)}
                      onMouseLeave={() => setFocus(null)}
                      aria-pressed={!off}
                      title={off ? "Afficher la ligne" : "Masquer la ligne"}
                    >
                      <span className="line-badge">{l}</span>
                      <span className="line-name">{r ? `${prettyName(r.from)} – ${prettyName(r.to)}` : l}</span>
                      <span className="line-count">{stats.perLine[l] ?? 0}</span>
                      <Glyph d={off ? GLYPHS.eyeOff : GLYPHS.eye} size={15} />
                    </button>
                  );
                })}
              </section>
            ))}
          </div>
        )}

        {!collapsed && <p className="disclaimer">Positions simulées sur les tracés OpenStreetMap</p>}
      </aside>

      {network && selection?.kind === "vehicle" && (
        <VehicleCard
          network={network}
          id={selection.id}
          vehicle={selectedVehicle}
          now={now}
          refKmh={refKmh(selectedVehicle?.line ?? "")}
          follow={follow}
          onFollow={() => setFollow((f) => !f)}
          onClose={() => select(null)}
        />
      )}
      {network && stop && (
        <StopCard
          network={network}
          stop={stop}
          vehicles={list}
          now={now}
          refKmh={refKmh}
          onPick={(id) => select({ kind: "vehicle", id })}
          onClose={() => select(null)}
        />
      )}
      {network && landmark && (
        <LandmarkCard
          landmark={landmark}
          network={network}
          onPickStop={(key) => select({ kind: "stop", key })}
          onClose={() => select(null)}
        />
      )}
    </main>
  );
}
