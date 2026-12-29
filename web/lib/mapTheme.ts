import type { Map as MlMap } from "maplibre-gl";

// Retouches the OpenFreeMap "liberty" style: warm mid-tone land, deep Atlantic blue,
// clear road hierarchy and fewer distractions. Layer ids come from the liberty style.

export const STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";

const PAINT: [string, string, unknown][] = [
  ["background", "background-color", "#e9e3d7"],
  ["landuse_residential", "fill-color", "#e4ddcf"],
  ["landuse_residential", "fill-opacity", 1],
  ["park", "fill-color", "#bcd6a3"],
  ["park", "fill-outline-color", "#a9c88e"],
  ["park_outline", "line-color", "#a9c88e"],
  ["landcover_grass", "fill-color", "#c5daad"],
  ["landcover_wood", "fill-color", "#a9cc8d"],
  ["landcover_sand", "fill-color", "#ece0bf"],
  ["landuse_pitch", "fill-color", "#c6dcaf"],
  ["landuse_cemetery", "fill-color", "#cdd6b6"],
  ["landuse_school", "fill-color", "#e6dfc6"],
  ["landuse_hospital", "fill-color", "#ecd9d6"],
  ["water", "fill-color", "#3f87c4"],
  ["waterway_river", "line-color", "#5d9fd3"],
  ["waterway_other", "line-color", "#5d9fd3"],
  ["natural_earth", "raster-opacity", 0.18],
  ["building", "fill-color", "#d9cfbf"],
  ["building", "fill-outline-color", "#c9bead"],
  ["building-3d", "fill-extrusion-color", "#dbd1c1"],
  ["building-3d", "fill-extrusion-opacity", 0.82],
  ["aeroway_fill", "fill-color", "#dcd6ca"],
  ["water_name_point_label", "text-color", "#eaf3fb"],
  ["water_name_point_label", "text-halo-color", "#2f6ea6"],
  ["water_name_line_label", "text-color", "#eaf3fb"],
  ["water_name_line_label", "text-halo-color", "#2f6ea6"],
  ["highway-name-major", "text-color", "#4a4337"],
  ["highway-name-major", "text-halo-color", "#fbf8f1"],
  ["highway-name-minor", "text-color", "#6b6355"],
  ["highway-name-minor", "text-halo-color", "#fbf8f1"],
];

const ROADS: [RegExp, string][] = [
  [/^(road|bridge|tunnel)_motorway(_link)?$/, "#f4c987"],
  [/^(road|bridge|tunnel)_motorway(_link)?_casing$/, "#c99a55"],
  [/^(road|bridge|tunnel)_trunk_primary$/, "#fffaf0"],
  [/^(road|bridge|tunnel)_(trunk_primary|secondary_tertiary|link)_casing$/, "#c4b7a1"],
  [/^(road|bridge|tunnel)_(secondary_tertiary|link)$/, "#ffffff"],
  [/^(road|bridge|tunnel)_(minor|street)$/, "#f8f4ec"],
  [/^(road|bridge|tunnel)_(minor|street|service_track)_casing$/, "#d6ccbb"],
  [/^(road|bridge|tunnel)_service_track$/, "#f3eee5"],
  [/^(road|bridge|tunnel)_(major|transit)_rail$/, "#ada392"],
];

const PLACE_LABELS = /^label_(city|city_capital|town|village|other|state)$/;
const HIDDEN = ["poi_transit", "poi_r20", "poi_r7", "road_one_way_arrow", "road_one_way_arrow_opposite"];

export function applyTheme(map: MlMap) {
  const has = (id: string) => Boolean(map.getLayer(id));
  for (const [id, prop, value] of PAINT) {
    if (has(id)) map.setPaintProperty(id, prop as "fill-color", value as string);
  }
  for (const layer of map.getStyle().layers) {
    for (const [re, color] of ROADS) {
      if (re.test(layer.id) && layer.type === "line") map.setPaintProperty(layer.id, "line-color", color);
    }
    if (PLACE_LABELS.test(layer.id)) {
      map.setPaintProperty(layer.id, "text-color", "#2a251e");
      map.setPaintProperty(layer.id, "text-halo-color", "rgba(247,243,235,0.92)");
    }
  }
  for (const id of HIDDEN) if (has(id)) map.setLayoutProperty(id, "visibility", "none");

  // shallow coastal water: a soft light band along every shoreline gives the ocean some depth
  if (has("water") && !has("water-shallow")) {
    map.addLayer(
      {
        id: "water-shallow",
        type: "line",
        source: "openmaptiles",
        "source-layer": "water",
        // ocean only: swimming pools are water polygons too and turned into blue smudges
        filter: ["==", ["get", "class"], "ocean"],
        paint: {
          "line-color": "#86c0ea",
          "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 8, 3, 12, 14, 16, 40],
          "line-blur": ["interpolate", ["exponential", 1.6], ["zoom"], 8, 3, 12, 14, 16, 40],
          // vector-tile outer rings run clockwise, so a positive offset pushes the band into the water
          "line-offset": ["interpolate", ["exponential", 1.6], ["zoom"], 8, 1.5, 12, 7, 16, 20],
          "line-opacity": 0.55,
        },
      },
      map.getLayer("waterway_tunnel") ? "waterway_tunnel" : undefined,
    );
    map.moveLayer("water", "water-shallow");
  }
}
