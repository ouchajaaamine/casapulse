"""Download well-known Casablanca landmarks from OpenStreetMap into a GeoJSON file for the map.

Data (c) OpenStreetMap contributors, ODbL 1.0.
usage: python3 scripts/fetch_osm_landmarks.py
"""
import json
import pathlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request

OVERPASS = "https://overpass-api.de/api/interpreter"
BBOX = "33.45,-7.80,33.70,-7.40"
OUT = pathlib.Path(__file__).resolve().parent.parent / "web/public/data/landmarks.geojson"

# label on the map, kind, Overpass filter, regex the OSM name must match
LANDMARKS = [
    ("Mosquée Hassan II", "mosque", 'nwr["amenity"="place_of_worship"]["name"]', r"Hassan II|الحسن الثاني"),
    ("Stade Mohammed V", "stadium", 'nwr["leisure"="stadium"]["name"]', r"Mohammed V|محمد الخامس"),
    ("Twin Center", "tower", 'nwr["name"~"Twin",i]', r"(?i)twin cent"),
    ("Morocco Mall", "mall", 'nwr["shop"="mall"]["name"]', r"Morocco Mall"),
    ("Gare Casa-Port", "station", 'nwr["railway"="station"]["name"]', r"Casa[- ]?Port"),
    ("Gare Casa-Voyageurs", "station", 'nwr["railway"="station"]["name"]', r"Voyageurs"),
    ("Place Mohammed V", "square", 'nwr["place"="square"]["name"]', r"Mohammed V"),
    ("Parc de la Ligue Arabe", "park", 'nwr["leisure"="park"]["name"]', r"Ligue Arabe"),
    ("Cathédrale du Sacré-Cœur", "church", 'nwr["building"]["name"]', r"Sacr[ée]"),
    ("Phare d'El Hank", "lighthouse", 'nwr["man_made"="lighthouse"]', r""),
    ("Grand Théâtre de Casablanca", "theatre", 'nwr["amenity"="theatre"]["name"]', r"Grand Th|Casa ?Arts"),
    # the downtown one, not "Marché Central du Maârif"
    ("Marché Central", "market", 'nwr["amenity"="marketplace"]["name"]', r"^March[ée] Central(?! du)"),
    ("Ancienne Médina", "old_town", 'nwr["name"]["place"]', r"Ancienne M[ée]dina|المدينة القديمة"),
]


def overpass(query):
    data = urllib.parse.urlencode({"data": query}).encode()
    req = urllib.request.Request(OVERPASS, data=data, headers={"User-Agent": "casapulse-osm-fetch"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)["elements"]
        except urllib.error.HTTPError as e:
            if e.code not in (429, 504) or attempt == 3:
                raise
            time.sleep(20 * (attempt + 1))


def main():
    filters = sorted({f for _, _, f, _ in LANDMARKS})
    elements = overpass(f"[out:json][timeout:120][bbox:{BBOX}];({';'.join(filters)};);out center tags;")

    features = []
    for label, kind, _, pattern in LANDMARKS:
        key = re.search(r'\["(\w+)"(?:="([^"]+)")?', _).groups()
        match = None
        for el in elements:
            tags = el.get("tags", {})
            if key[0] not in tags or (key[1] and tags[key[0]] != key[1]):
                continue
            names = " ".join(v for k, v in tags.items() if k.startswith("name"))
            if re.search(pattern, names):
                match = el
                break
        if not match:
            print(f"  not found: {label}")
            continue
        lon, lat = (match["lon"], match["lat"]) if "lon" in match else (match["center"]["lon"], match["center"]["lat"])
        features.append({
            "type": "Feature",
            "properties": {"name": label, "kind": kind, "osm": f"{match['type']}/{match['id']}"},
            "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
        })
        print(f"  {label:30} {match['type']}/{match['id']}  {match['tags'].get('name', '')}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "type": "FeatureCollection",
        "attribution": "(c) OpenStreetMap contributors, ODbL 1.0",
        "features": features,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{OUT} : {len(features)} landmarks")


if __name__ == "__main__":
    main()
