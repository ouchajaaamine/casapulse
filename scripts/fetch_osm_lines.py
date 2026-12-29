"""Download Casablanca tram and busway routes from OpenStreetMap into a GeoJSON file.

Data (c) OpenStreetMap contributors, ODbL 1.0.
usage: python3 scripts/fetch_osm_lines.py
"""
import json
import math
import pathlib
import urllib.parse
import urllib.request

OVERPASS = "https://overpass-api.de/api/interpreter"
BBOX = "33.45,-7.80,33.70,-7.40"
LINES = ["T1", "T2", "T3", "T4", "BW1", "BW2"]
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "services/simulator/data/lines.geojson"
# the map loads the same file as a static asset
WEB_OUT = ROOT / "web/public/data/lines.geojson"

QUERY = f"""[out:json][timeout:90][bbox:{BBOX}];
relation["type"="route"]["route"~"^(tram|bus)$"]["ref"~"^({'|'.join(LINES)})$"]->.r;
.r out geom;
node(r.r);
out tags;"""


def dist_m(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[1], a[0], b[1], b[0]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def chain(ways):
    """Join the route's ways into one ordered polyline."""
    line = list(ways[0])
    if len(ways) > 1 and min(dist_m(line[0], p) for p in (ways[1][0], ways[1][-1])) < \
            min(dist_m(line[-1], p) for p in (ways[1][0], ways[1][-1])):
        line.reverse()
    for w in ways[1:]:
        if dist_m(line[-1], w[-1]) < dist_m(line[-1], w[0]):
            w = list(reversed(w))
        line.extend(w[1:] if dist_m(line[-1], w[0]) < 1 else w)
    return line


def main():
    req = urllib.request.Request(OVERPASS, data=urllib.parse.urlencode({"data": QUERY}).encode(),
                                 headers={"User-Agent": "casapulse/1.0"})
    data = json.load(urllib.request.urlopen(req, timeout=120))

    names = {e["id"]: e.get("tags", {}).get("name", "") for e in data["elements"] if e["type"] == "node"}
    relations = [e for e in data["elements"] if e["type"] == "relation"]

    features = []
    for rel in sorted(relations, key=lambda r: (LINES.index(r["tags"]["ref"]), r["id"])):
        ways = [[(round(p["lon"], 6), round(p["lat"], 6)) for p in m["geometry"]]
                for m in rel["members"]
                if m["type"] == "way" and m.get("role", "") in ("", "forward", "backward") and "geometry" in m]
        stops = [{"name": names.get(m["ref"], ""), "osm_id": m["ref"], "lon": round(m["lon"], 6), "lat": round(m["lat"], 6)}
                 for m in rel["members"] if m["type"] == "node" and "lon" in m]
        coords = chain(ways)
        features.append({
            "type": "Feature",
            "properties": {
                "line": rel["tags"]["ref"],
                "mode": rel["tags"]["route"],
                "name": rel["tags"].get("name", ""),
                "from": rel["tags"].get("from", ""),
                "to": rel["tags"].get("to", ""),
                "osm_relation": rel["id"],
                "length_m": round(sum(dist_m(coords[i], coords[i + 1]) for i in range(len(coords) - 1))),
                "stops": stops,
            },
            "geometry": {"type": "LineString", "coordinates": coords},
        })

    text = json.dumps({
        "type": "FeatureCollection",
        "attribution": "(c) OpenStreetMap contributors, ODbL 1.0",
        "features": features,
    }, ensure_ascii=False, separators=(",", ":"))
    for out in (OUT, WEB_OUT):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"{out} : {len(features)} routes")


if __name__ == "__main__":
    main()
