// Hand-drawn SVG assets for the map. Every vehicle points north (front at the top); the map rotates it.

export type VehicleKind = "tram" | "bus";

function mix(hex: string, target: number, amount: number): string {
  const n = parseInt(hex.slice(1), 16);
  const ch = [n >> 16, (n >> 8) & 255, n & 255].map((c) => Math.round(c + (target - c) * amount));
  return `#${ch.map((c) => c.toString(16).padStart(2, "0")).join("")}`;
}
const darker = (hex: string, a = 0.35) => mix(hex, 0, a);
const lighter = (hex: string, a = 0.35) => mix(hex, 255, a);

const GLASS = "#e9f2fb";
const OUTLINE = "#ffffff";
// thin dark edge outside the white one: keeps the vehicle readable on its own line colour
const EDGE = "#0b1220";

function svg(w: number, h: number, body: string, defs = ""): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${w * 2}" height="${h * 2}" viewBox="0 0 ${w} ${h}">
<defs><filter id="sh" x="-50%" y="-30%" width="200%" height="160%"><feGaussianBlur stdDeviation="1.6"/></filter>${defs}</defs>${body}</svg>`;
}

function pauseBadge(cx: number, cy: number, color: string): string {
  return `<circle cx="${cx}" cy="${cy}" r="5.4" fill="${color}" stroke="#fff" stroke-width="1"/>
<rect x="${cx - 2.4}" y="${cy - 2.6}" width="1.7" height="5.2" rx=".6" fill="#fff"/>
<rect x="${cx + 0.7}" y="${cy - 2.6}" width="1.7" height="5.2" rx=".6" fill="#fff"/>`;
}

function sideWindows(x: number, y0: number, y1: number): string {
  let out = "";
  for (let y = y0; y + 3 <= y1; y += 4.4) out += `<rect x="${x}" y="${y}" width="1.5" height="3" rx=".5" fill="#4b5567" opacity=".55"/>`;
  return out;
}

// livery: off-white body so the vehicle stands out on its own coloured track,
// line colour on the rim and the nose. Rings from outside in: dark edge, white, line colour.
const BODY = "#f6f4ee";
const ROOF = "#e2dfd6";
const ROOF_LINE = "#b3ad9f";

function outlined(shapes: string, c: string): string {
  return `<g stroke="${EDGE}" stroke-width="5.2" stroke-linejoin="round" opacity=".6" fill="none">${shapes}</g>
<g stroke="#ffffff" stroke-width="3.6" stroke-linejoin="round" fill="none">${shapes}</g>
<g stroke="${c}" stroke-width="1.9" stroke-linejoin="round" fill="${BODY}">${shapes}</g>`;
}

// three articulated cars, rounded noses, glazing, roof units and a pantograph
function tramDetail(c: string, moving: boolean): string {
  const cars = `
<path d="M6 30.5V12.5Q6 3.2 15 3.2T24 12.5V30.5Z"/>
<rect x="6" y="32.2" width="18" height="28.6" rx="1.6"/>
<path d="M6 62.5H24V87.5Q24 96.8 15 96.8T6 87.5Z"/>`;
  return svg(30, 100, `
<rect x="5.5" y="7" width="19" height="91" rx="8" fill="#0b1220" opacity=".38" filter="url(#sh)"/>
${outlined(cars, c)}
<path d="M7 13Q7 4.2 15 4.2T23 13V15.5Q15 11.8 7 15.5Z" fill="${c}"/>
<path d="M7 87V84.5Q15 88.2 23 84.5V87Q23 95.8 15 95.8T7 87Z" fill="${c}"/>
<rect x="8" y="29.8" width="14" height="3.1" rx="1" fill="#3b4252"/>
<rect x="8" y="60.2" width="14" height="3.1" rx="1" fill="#3b4252"/>
<path d="M9 10.8Q15 5.6 21 10.8L20.6 13.4Q15 10.8 9.4 13.4Z" fill="${GLASS}"/>
<rect x="11" y="18" width="8" height="9" rx="1.8" fill="${ROOF}" stroke="${ROOF_LINE}" stroke-width=".6"/>
<rect x="11" y="37" width="8" height="19" rx="1.8" fill="${ROOF}" stroke="${ROOF_LINE}" stroke-width=".6"/>
<path d="M12.2 42.5L17.8 50.5M17.8 42.5L12.2 50.5" stroke="#4b5567" stroke-width="1"/>
<rect x="11" y="66" width="8" height="13" rx="1.8" fill="${ROOF}" stroke="${ROOF_LINE}" stroke-width=".6"/>
${sideWindows(7.4, 17, 29)}${sideWindows(21.1, 17, 29)}
${sideWindows(7.4, 34, 59)}${sideWindows(21.1, 34, 59)}
${sideWindows(7.4, 64.5, 82)}${sideWindows(21.1, 64.5, 82)}
<circle cx="10.2" cy="6.4" r="1.05" fill="#fff6bf"/><circle cx="19.8" cy="6.4" r="1.05" fill="#fff6bf"/>
${moving ? "" : pauseBadge(15, 46.5, c)}`);
}

// articulated BRT bus: square front, mirrors, accordion joint
function busDetail(c: string, moving: boolean): string {
  const bodies = `<rect x="6" y="3" width="18" height="39.5" rx="3.6"/>
<rect x="6" y="47.5" width="18" height="29.5" rx="3.6"/>`;
  let bellows = "";
  for (let y = 42.6; y < 47; y += 1.1) bellows += `<rect x="7.4" y="${y}" width="15.2" height=".55" fill="#fff" opacity=".35"/>`;
  return svg(30, 80, `
<rect x="5.5" y="6" width="19" height="72" rx="5" fill="#0b1220" opacity=".38" filter="url(#sh)"/>
<rect x="2.6" y="7" width="3.6" height="2.2" rx=".8" fill="#334155"/>
<rect x="23.8" y="7" width="3.6" height="2.2" rx=".8" fill="#334155"/>
${outlined(bodies, c)}
<path d="M7 7Q7 4 10 4H20Q23 4 23 7V11H7Z" fill="${c}"/>
<rect x="7" y="42" width="16" height="5.8" rx="1.2" fill="#2a3140"/>${bellows}
<rect x="8.6" y="5.4" width="12.8" height="3.8" rx="1.4" fill="${GLASS}"/>
<rect x="7" y="72" width="16" height="4" rx="1.4" fill="${c}"/>
<rect x="10.5" y="15" width="9" height="8" rx="1.6" fill="${ROOF}" stroke="${ROOF_LINE}" stroke-width=".6"/>
<rect x="10.5" y="27" width="9" height="11" rx="1.6" fill="${ROOF}" stroke="${ROOF_LINE}" stroke-width=".6"/>
<rect x="10.5" y="53" width="9" height="15" rx="1.6" fill="${ROOF}" stroke="${ROOF_LINE}" stroke-width=".6"/>
${sideWindows(7.4, 13, 41)}${sideWindows(21.1, 13, 41)}
${sideWindows(7.4, 50, 70)}${sideWindows(21.1, 50, 70)}
${moving ? "" : pauseBadge(15, 33, c)}`);
}

// low zoom: a compact pointed token for trams, a squarer one with a nose tab for buses
function compact(kind: VehicleKind, c: string, moving: boolean): string {
  const d =
    kind === "tram"
      ? "M16 3.5L24 11.5V27Q24 29.5 21.5 29.5H10.5Q8 29.5 8 27V11.5Z"
      : "M13 5.2L16 2.4L19 5.2H21.5Q24.5 5.2 24.5 8.2V26.5Q24.5 29.5 21.5 29.5H10.5Q7.5 29.5 7.5 26.5V8.2Q7.5 5.2 10.5 5.2Z";
  const body = `<path d="${d}" fill="none" stroke="${EDGE}" stroke-width="4.4" stroke-linejoin="round" opacity=".6"/>
<path d="${d}" fill="${c}" stroke="${OUTLINE}" stroke-width="2.4" stroke-linejoin="round"/>`;
  const sign = moving
    ? `<path d="M12 19.5L16 14.5L20 19.5" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>`
    : `<rect x="12.6" y="14" width="2.3" height="8" rx=".8" fill="#fff"/><rect x="17.1" y="14" width="2.3" height="8" rx=".8" fill="#fff"/>`;
  return svg(32, 34, `<ellipse cx="16" cy="19" rx="9.5" ry="12.5" fill="#0b1220" opacity=".35" filter="url(#sh)"/>${body}${sign}`);
}

// low zoom, part 1: a puck that never rotates, so the line code stays readable.
// moving = white with a coloured ring, stopped = solid line colour.
export function puckSvg(line: string, c: string, moving: boolean): string {
  const fill = moving ? "#ffffff" : c;
  const text = moving ? darker(c, 0.2) : "#ffffff";
  const size = line.length > 2 ? 8.6 : 10.4;
  return svg(
    40,
    40,
    `<circle cx="20" cy="21.4" r="12.5" fill="#0b1220" opacity=".32" filter="url(#sh)"/>
<circle cx="20" cy="20" r="12.6" fill="${EDGE}" opacity=".55"/>
<circle cx="20" cy="20" r="11.6" fill="${c}"/>
<circle cx="20" cy="20" r="${moving ? 8.6 : 9.4}" fill="${fill}"/>
<text x="20" y="20" dy="${size * 0.36}" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-weight="700" font-size="${size}" letter-spacing="-.2" fill="${text}">${line}</text>`,
  );
}

// low zoom, part 2: the pointer drawn ahead of the puck; only this layer rotates with the heading
export function pointerSvg(c: string): string {
  return svg(
    40,
    40,
    `<path d="M20 0.6L28.4 11Q20 7.6 11.6 11Z" fill="none" stroke="${EDGE}" stroke-width="3.4" stroke-linejoin="round" opacity=".5"/>
<path d="M20 0.6L28.4 11Q20 7.6 11.6 11Z" fill="${c}" stroke="#ffffff" stroke-width="1.8" stroke-linejoin="round"/>`,
  );
}

export function vehicleSvg(kind: VehicleKind, color: string, moving: boolean, detail: boolean): string {
  if (!detail) return compact(kind, color, moving);
  return kind === "tram" ? tramDetail(color, moving) : busDetail(color, moving);
}

// ---------- landmarks: small illustrations on a round white token ----------

const SAND = "#e9dcc0";
const STONE = "#d4c3a0";
const TEAL = "#2c8a7b";
const INK = "#3b4556";

const LANDMARK_ART: Record<string, string> = {
  mosque: `
<rect x="5" y="29" width="30" height="4" rx="1" fill="${STONE}"/>
<rect x="8" y="22" width="19" height="7" fill="${SAND}"/>
<path d="M10 22Q17.5 14.5 25 22Z" fill="${TEAL}"/>
<path d="M10.5 29V26.2Q11.8 24.4 13.1 26.2V29M15.5 29V26.2Q16.8 24.4 18.1 26.2V29M20.5 29V26.2Q21.8 24.4 23.1 26.2V29" fill="none" stroke="${STONE}" stroke-width=".9"/>
<rect x="27" y="6" width="6.4" height="23" fill="#f1e6cf" stroke="${STONE}" stroke-width=".7"/>
<rect x="27" y="10" width="6.4" height="1.8" fill="${TEAL}"/>
<rect x="27" y="17" width="6.4" height="1.8" fill="${TEAL}"/>
<rect x="28.6" y="2.6" width="3.2" height="3.6" fill="${TEAL}"/>
<line x1="30.2" y1="0.8" x2="30.2" y2="2.6" stroke="${INK}" stroke-width=".7"/>`,
  stadium: `
<ellipse cx="20" cy="22" rx="16" ry="10.5" fill="#e6e9ee" stroke="#9aa5b6" stroke-width="1"/>
<ellipse cx="20" cy="22" rx="10.5" ry="6" fill="#4fae69"/>
<line x1="20" y1="16.2" x2="20" y2="27.8" stroke="#fff" stroke-width=".8"/>
<circle cx="20" cy="22" r="2" fill="none" stroke="#fff" stroke-width=".8"/>
<path d="M5 19Q20 7 35 19" fill="none" stroke="#7b889b" stroke-width="2" stroke-linecap="round"/>`,
  tower: `
<rect x="5" y="32" width="30" height="3" rx="1" fill="${STONE}"/>
<rect x="9" y="7" width="9" height="25" fill="#3d5f8c"/><rect x="22" y="7" width="9" height="25" fill="#2f4d77"/>
<path d="M9 7L13.5 3L18 7Z" fill="#2f4d77"/><path d="M22 7L26.5 3L31 7Z" fill="#253f63"/>
<path d="M11 11H16M11 15H16M11 19H16M11 23H16M11 27H16M24 11H29M24 15H29M24 19H29M24 23H29M24 27H29" stroke="#9cc0ea" stroke-width="1"/>`,
  mall: `
<rect x="5" y="16" width="30" height="17" rx="2" fill="#f2eee7" stroke="#c9c0b2" stroke-width=".8"/>
<path d="M5 16Q20 6 35 16Z" fill="#88b7df"/>
<rect x="16" y="24" width="8" height="9" rx="1" fill="#5b7ea6"/>
<path d="M8 33V24M8 24Q4 22 3 25M8 24Q12 22 13 25M8 24Q6 20 3.5 21" fill="none" stroke="#3f8a50" stroke-width="1.3" stroke-linecap="round"/>`,
  station: `
<path d="M8 36L12 30M32 36L28 30" stroke="#7c8494" stroke-width="1.4" stroke-linecap="round"/>
<rect x="10" y="5" width="20" height="26" rx="7" fill="#e0662d"/>
<rect x="13" y="9" width="14" height="8" rx="2.4" fill="#d7e8f7"/>
<rect x="12" y="20" width="16" height="3" fill="#fff" opacity=".85"/>
<circle cx="14.5" cy="27" r="1.6" fill="#fff6bf"/><circle cx="25.5" cy="27" r="1.6" fill="#fff6bf"/>`,
  square: `
<ellipse cx="20" cy="30" rx="15" ry="4.5" fill="#cfe2f1" stroke="#9db8ce" stroke-width=".9"/>
<rect x="18" y="17" width="4" height="13" rx="1" fill="#eae2d2" stroke="${STONE}" stroke-width=".7"/>
<path d="M20 17Q14 11 11 26M20 17Q26 11 29 26M20 17V8" fill="none" stroke="#5ea9df" stroke-width="1.5" stroke-linecap="round"/>`,
  park: `
<ellipse cx="20" cy="32" rx="15" ry="3.5" fill="#b9d89f"/>
<rect x="13.3" y="21" width="1.8" height="10" fill="#8a6a4a"/><rect x="25" y="18" width="1.8" height="13" fill="#8a6a4a"/>
<circle cx="14.2" cy="18" r="6.5" fill="#57a463"/><circle cx="25.9" cy="13.5" r="7.5" fill="#3e8f52"/>`,
  church: `
<rect x="9" y="15" width="22" height="18" fill="#f7f4ee" stroke="#bdb5a7" stroke-width=".8"/>
<path d="M9 15V7L12 3L15 7V15M25 15V7L28 3L31 7V15" fill="#f7f4ee" stroke="#bdb5a7" stroke-width=".8"/>
<circle cx="20" cy="20.5" r="3.2" fill="#9cc0ea" stroke="#bdb5a7" stroke-width=".6"/>
<path d="M17.5 33V28Q20 25.5 22.5 28V33" fill="#8a7f6e"/>`,
  lighthouse: `
<path d="M4 9L13 12M4 17L13 14M36 9L27 12M36 17L27 14" stroke="#f3c94e" stroke-width="1.2" stroke-linecap="round"/>
<path d="M16 34L17.5 15H22.5L24 34Z" fill="#f7f5f0" stroke="#bdb5a7" stroke-width=".8"/>
<rect x="15.5" y="13" width="9" height="2.4" fill="${INK}"/>
<rect x="17.2" y="8" width="5.6" height="5" fill="#ffd95c" stroke="${INK}" stroke-width=".7"/>
<path d="M16.6 8L20 4.6L23.4 8Z" fill="#c2452d"/>
<rect x="11" y="33" width="18" height="2.4" rx="1" fill="${STONE}"/>`,
  theatre: `
<rect x="6" y="22" width="28" height="11" fill="#cfe0f0" stroke="#9db8ce" stroke-width=".8"/>
<path d="M4 22Q12 12 20 18T36 16V22Z" fill="#fbfaf7" stroke="#bdb5a7" stroke-width=".8"/>
<path d="M10 25V33M15 25V33M20 25V33M25 25V33M30 25V33" stroke="#9db8ce" stroke-width=".8"/>`,
  old_town: `
<path d="M5 33V15H8V12.5H11V15H14V12.5H17V15H23V12.5H26V15H29V12.5H32V15H35V33Z" fill="#dcbf8f" stroke="#b99a68" stroke-width=".8"/>
<path d="M15.5 33V24Q20 17.5 24.5 24V33Z" fill="#6b4f33"/>
<path d="M17 24Q20 20 23 24" fill="none" stroke="#f1e6cf" stroke-width=".9"/>`,
};

export const LANDMARK_KINDS = Object.keys(LANDMARK_ART);

export function landmarkSvg(kind: string): string {
  const art = LANDMARK_ART[kind] ?? LANDMARK_ART.square;
  return svg(
    48,
    48,
    `<circle cx="24" cy="25.5" r="20" fill="#0b1220" opacity=".28" filter="url(#sh)"/>
<circle cx="24" cy="24" r="21" fill="#fffdf9" stroke="rgba(15,23,42,.10)" stroke-width="1"/>
<g transform="translate(5.2 4.6) scale(.94)">${art}</g>`,
  );
}

export function svgDataUrl(markup: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(markup)}`;
}

export function loadSvg(markup: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = svgDataUrl(markup);
  });
}

// minimal UI glyphs (24px grid, stroke icons)
export const GLYPHS = {
  tram: "M8 3h8M12 3v3M7 6h10a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2zM5 12h14M9 21l1.5-3M15 21l-1.5-3",
  bus: "M6 4h12a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM4 11h16M8 18v2M16 18v2M7.5 14.5h.01M16.5 14.5h.01",
  eye: "M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  eyeOff: "M3 3l18 18M10.6 5.6A10 10 0 0 1 12 5.5c6.4 0 10 6.5 10 6.5a17 17 0 0 1-3.2 3.9M6.6 6.6A16.6 16.6 0 0 0 2 12s3.6 6.5 10 6.5a9.6 9.6 0 0 0 4.4-1.1",
  chevronUp: "M6 15l6-6 6 6",
  chevronDown: "M6 9l6 6 6-6",
  close: "M6 6l12 12M18 6L6 18",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  frame: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
  locate: "M12 3v3M12 18v3M3 12h3M18 12h3M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z",
};
