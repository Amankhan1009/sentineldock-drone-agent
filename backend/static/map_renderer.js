/**
 * High-precision SVG overhead property surveillance renderer.
 * Draws geofence zones, drone dock, flight trajectory, camera FOV cone,
 * moving vehicles/people/hazards, bounding boxes, and RGB/night/thermal/fog effects.
 */

const COLOR_MAP = {
  blue: "#3b82f6",
  white: "#e2e8f0",
  black: "#1e293b",
  gray: "#94a3b8",
  "dark-gray": "#475569",
  red: "#ef4444",
  orange: "#f97316",
  brown: "#a16207",
  "neon-yellow": "#d9f99d",
  dark: "#334155",
};

function classColor(objClass, authorized) {
  if (objClass === "hazard") return "#ef4444";
  if (objClass === "noise") return "#64748b";
  if (objClass === "animal") return "#a3e635";
  if (authorized) return "#22c55e";
  if (objClass === "person") return "#fb7185";
  return "#f59e0b";
}

function escapeXml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// Convert property coordinates (0..100, y-up) to SVG viewBox (0..1000 x 0..720, y-down)
function toSvgX(px) {
  return px * 10;
}
function toSvgY(py) {
  return (100 - py) * 7.2;
}

export function renderPropertyMap({
  propertyMap,
  frames,
  currentIndex,
  viewMode = "auto",
  showZones = true,
  entitiesByFrame = {},
}) {
  const frame = frames[currentIndex];
  if (!frame || !propertyMap) return "";

  const tel = frame.telemetry;
  const isThermal =
    viewMode === "thermal" || (viewMode === "auto" && tel.sensor_mode === "thermal_fusion");
  const isNight =
    !isThermal && (tel.weather === "night" || tel.weather === "dusk" || tel.sensor_mode === "low_light");
  const isFog = tel.weather === "fog" || tel.visibility < 0.45;

  const bgFill = isThermal ? "#0b1124" : isNight ? "#07101b" : "#0e1d1c";
  const fenceStroke = isThermal ? "#334155" : "#475569";

  // Flight path polyline up to current frame
  const pathPts = frames
    .slice(0, currentIndex + 1)
    .map((f) => `${toSvgX(f.telemetry.pos_x).toFixed(1)},${toSvgY(f.telemetry.pos_y).toFixed(1)}`)
    .join(" ");

  // Zone rects
  const zonesSvg = (propertyMap.zones || [])
    .map((z) => {
      const x = toSvgX(z.x_min);
      const y = toSvgY(z.y_max);
      const w = (z.x_max - z.x_min) * 10;
      const h = (z.y_max - z.y_min) * 7.2;
      const isFocused = z.zone_id === frame.zone_id;
      const isBuilding = z.zone_type === "building" || z.zone_type === "hazard_sensitive";
      const fill = isThermal
        ? isBuilding
          ? "rgba(30, 58, 138, 0.28)"
          : "rgba(15, 23, 42, 0.35)"
        : z.zone_id === "east_road"
        ? "rgba(30, 41, 59, 0.65)"
        : z.zone_id === "driveway"
        ? "rgba(51, 65, 85, 0.48)"
        : z.zone_id === "south_lawn"
        ? "rgba(16, 185, 129, 0.08)"
        : z.zone_id === "fuel_shed"
        ? "rgba(239, 68, 68, 0.12)"
        : z.zone_id === "drone_dock"
        ? "rgba(34, 197, 94, 0.14)"
        : isBuilding
        ? "rgba(56, 189, 248, 0.08)"
        : "rgba(245, 158, 11, 0.05)";
      const stroke = isFocused ? "#38bdf8" : z.color;
      const strokeOpacity = isFocused ? 0.95 : 0.4;
      const dash = z.zone_type === "perimeter" || z.zone_type === "exterior" ? 'stroke-dasharray="6,4"' : "";

      return `
        <g>
          <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="6"
            fill="${fill}" stroke="${stroke}" stroke-opacity="${strokeOpacity}"
            stroke-width="${isFocused ? 2.2 : 1.1}" ${dash} />
          ${
            showZones
              ? `<text x="${x + 7}" y="${y + 16}" fill="${isFocused ? "#e0f2fe" : "#94a3b8"}"
                  font-size="11" font-family="ui-monospace, monospace" font-weight="${isFocused ? "700" : "500"}"
                  opacity="${isFocused ? 1 : 0.78}">${escapeXml(z.name.toUpperCase())}</text>`
              : ""
          }
          ${
            z.zone_id === "main_gate"
              ? `<line x1="${x + 6}" y1="${toSvgY(20)}" x2="${x + w - 6}" y2="${toSvgY(20)}"
                   stroke="${tel.gate_open ? "#f59e0b" : "#22c55e"}" stroke-width="3.5"
                   stroke-dasharray="${tel.gate_open ? "10,16" : "none"}" />
                 <text x="${x + w - 8}" y="${toSvgY(20) - 6}" text-anchor="end" font-size="9.5"
                   font-family="ui-monospace, monospace" fill="${tel.gate_open ? "#fcd34d" : "#86efac"}">
                   BARRIER: ${tel.gate_open ? "OPEN" : "LOCKED"}
                 </text>`
              : ""
          }
        </g>`;
    })
    .join("");

  // Drone dock pad symbol
  const dockX = toSvgX(propertyMap.dock_position.x);
  const dockY = toSvgY(propertyMap.dock_position.y);
  const dockSvg = `
    <g transform="translate(${dockX}, ${dockY})">
      <circle r="22" fill="rgba(34,197,94,0.12)" stroke="#22c55e" stroke-width="1.5" stroke-dasharray="4,3"/>
      <rect x="-10" y="-10" width="20" height="20" rx="3" fill="#0b1f18" stroke="#22c55e" stroke-width="1.5"/>
      <text y="4" text-anchor="middle" fill="#86efac" font-size="11" font-weight="700" font-family="ui-monospace, monospace">H</text>
    </g>`;

  // Detections with bounding boxes, silhouettes, and thermal glow
  const frameAlertIds = new Set((frame.alerts || []).flatMap((a) => a.entity_ids || []));
  const detsSvg = (frame.detections || [])
    .map((d, idx) => {
      const cx = toSvgX(d.x);
      const cy = toSvgY(d.y);
      const bw = Math.max(26, d.w * 10);
      const bh = Math.max(22, d.h * 7.2);
      const c = classColor(d.obj_class, d.authorized);
      const bodyFill = isThermal
        ? d.thermal_signature === "extreme"
          ? "#fef08a"
          : d.thermal_signature === "hot"
          ? "#f97316"
          : d.thermal_signature === "warm"
          ? "#fb7185"
          : "#38bdf8"
        : COLOR_MAP[d.color] || c;
      const eid = (entitiesByFrame[frame.frame_id] || [])[idx] || "";
      const isAlerted = frameAlertIds.has(eid) || (d.obj_class === "hazard");

      let shape = "";
      if (d.obj_class === "vehicle") {
        shape = `
          <g transform="translate(${cx},${cy}) rotate(${d.heading_deg || 0})">
            <rect x="${-bw * 0.42}" y="${-bh * 0.34}" width="${bw * 0.84}" height="${bh * 0.68}" rx="5"
              fill="${bodyFill}" stroke="#e2e8f0" stroke-width="1"/>
            <rect x="${-bw * 0.18}" y="${-bh * 0.25}" width="${bw * 0.38}" height="${bh * 0.5}" rx="3"
              fill="rgba(15,23,42,0.7)"/>
          </g>`;
      } else if (d.obj_class === "person") {
        shape = `
          <g transform="translate(${cx},${cy})">
            ${isThermal && d.thermal_signature !== "none" ? `<circle r="20" fill="url(#thermalGlow)" opacity="0.9"/>` : ""}
            <circle r="7.5" fill="${bodyFill}" stroke="#f8fafc" stroke-width="1.2"/>
            ${d.motion_state === "pacing" ? `<circle r="14" fill="none" stroke="#fb7185" stroke-width="1.2" stroke-dasharray="3,3"><animate attributeName="r" values="10;18;10" dur="1.6s" repeatCount="indefinite"/></circle>` : ""}
          </g>`;
      } else if (d.obj_class === "hazard") {
        const isFire = (d.subtype || "").toLowerCase().includes("fire") || d.thermal_signature === "extreme";
        shape = `
          <g transform="translate(${cx},${cy})">
            <circle r="${isFire ? 42 : 34}" fill="${isFire ? "url(#fireGlow)" : "rgba(148,163,184,0.38)"}">
              <animate attributeName="r" values="${isFire ? "34;48;34" : "28;38;28"}" dur="1.8s" repeatCount="indefinite"/>
            </circle>
            ${isFire ? `<polygon points="0,-16 11,10 -11,10" fill="#fb923c" stroke="#fef08a" stroke-width="1.5"/>` : `<circle r="14" fill="rgba(148,163,184,0.65)" stroke="#cbd5e1" stroke-width="1"/>`}
          </g>`;
      } else if (d.obj_class === "animal") {
        shape = `<ellipse cx="${cx}" cy="${cy}" rx="9" ry="5.5" fill="${bodyFill}" stroke="#ecfccb" stroke-width="1"/>`;
      } else {
        shape = `<ellipse cx="${cx}" cy="${cy}" rx="${bw * 0.4}" ry="${bh * 0.35}" fill="rgba(148,163,184,0.2)" stroke="#64748b" stroke-dasharray="3,3"/>`;
      }

      const labelTxt = `${eid ? eid + " · " : ""}${d.label} (${Math.round(d.confidence * 100)}%)`;
      const tagW = Math.min(250, Math.max(95, labelTxt.length * 6.2));
      const boxY = cy - bh / 2 - 6;
      const droneY = toSvgY(tel.pos_y);
      const droneAbove = droneY < cy && Math.abs(droneY - cy) < 90 && Math.abs(toSvgX(tel.pos_x) - cx) < 120;
      const tagX = Math.min(990 - tagW, Math.max(10, cx - bw / 2 - 6));
      const tagY = droneAbove || boxY < 26 ? Math.min(698, boxY + bh + 16) : boxY - 19;

      return `
        <g>
          ${shape}
          <rect x="${cx - bw / 2 - 6}" y="${boxY}" width="${bw + 12}" height="${bh + 12}" rx="4"
            fill="none" stroke="${c}" stroke-width="${isAlerted ? 2.4 : 1.6}"
            ${d.obj_class === "noise" ? 'stroke-dasharray="4,3"' : ""} />
          <rect x="${tagX}" y="${tagY}" width="${tagW}" height="17" rx="3"
            fill="rgba(6, 10, 17, 0.92)" stroke="${c}" stroke-width="1"/>
          <text x="${tagX + 5}" y="${tagY + 12}" fill="${c}" font-size="10" font-weight="700"
            font-family="ui-monospace, monospace">${escapeXml(labelTxt)}</text>
        </g>`;
    })
    .join("");

  // Drone position + camera FOV cone
  const dx = toSvgX(tel.pos_x);
  const dy = toSvgY(tel.pos_y);
  const headRad = ((tel.heading_deg || 0) - 90) * (Math.PI / 180);
  const fovLen = 135;
  const spread = 0.42;
  const p1x = dx + Math.cos(headRad - spread) * fovLen;
  const p1y = dy + Math.sin(headRad - spread) * fovLen;
  const p2x = dx + Math.cos(headRad + spread) * fovLen;
  const p2y = dy + Math.sin(headRad + spread) * fovLen;

  const droneSvg = `
    <g>
      ${
        tel.dock_status !== "docked"
          ? `<polygon points="${dx},${dy} ${p1x.toFixed(1)},${p1y.toFixed(1)} ${p2x.toFixed(1)},${p2y.toFixed(1)}"
               fill="url(#fovCone)" opacity="0.55" />`
          : ""
      }
      <g transform="translate(${dx},${dy})">
        <circle r="16" fill="none" stroke="#38bdf8" stroke-opacity="0.5" stroke-width="1.2">
          <animate attributeName="r" values="12;24;12" dur="2.2s" repeatCount="indefinite"/>
          <animate attributeName="stroke-opacity" values="0.7;0.1;0.7" dur="2.2s" repeatCount="indefinite"/>
        </circle>
        <line x1="-10" y1="-10" x2="10" y2="10" stroke="#e2e8f0" stroke-width="2"/>
        <line x1="10" y1="-10" x2="-10" y2="10" stroke="#e2e8f0" stroke-width="2"/>
        <circle cx="-10" cy="-10" r="4.5" fill="none" stroke="#38bdf8" stroke-width="1.5"/>
        <circle cx="10" cy="-10" r="4.5" fill="none" stroke="#38bdf8" stroke-width="1.5"/>
        <circle cx="-10" cy="10" r="4.5" fill="none" stroke="#38bdf8" stroke-width="1.5"/>
        <circle cx="10" cy="10" r="4.5" fill="none" stroke="#38bdf8" stroke-width="1.5"/>
        <circle r="5" fill="#0ea5e9" stroke="#fff" stroke-width="1.3"/>
      </g>
    </g>`;

  // Fog / night shader overlay
  const fogOverlay = isFog
    ? `<rect x="0" y="0" width="1000" height="720" fill="url(#fogGrad)" pointer-events="none"/>`
    : "";
  const nightTint = isNight
    ? `<rect x="0" y="0" width="1000" height="720" fill="rgba(2, 6, 23, 0.25)" pointer-events="none"/>`
    : "";

  return `
  <svg viewBox="0 0 1000 720" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <pattern id="tgrid" width="40" height="40" patternUnits="userSpaceOnUse">
        <path d="M 40 0 L 0 0 0 40" fill="none" stroke="${isThermal ? "#1e3a8a" : "#1e293b"}" stroke-width="0.6" opacity="0.5"/>
      </pattern>
      <radialGradient id="fovCone" cx="0%" cy="50%" r="100%">
        <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.48"/>
        <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.02"/>
      </radialGradient>
      <radialGradient id="thermalGlow">
        <stop offset="0%" stop-color="#fde047" stop-opacity="0.9"/>
        <stop offset="50%" stop-color="#f43f5e" stop-opacity="0.45"/>
        <stop offset="100%" stop-color="#4c1d95" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="fireGlow">
        <stop offset="0%" stop-color="#fef08a" stop-opacity="0.95"/>
        <stop offset="45%" stop-color="#ef4444" stop-opacity="0.65"/>
        <stop offset="100%" stop-color="#ef4444" stop-opacity="0"/>
      </radialGradient>
      <linearGradient id="fogGrad" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#cbd5e1" stop-opacity="0.22"/>
        <stop offset="50%" stop-color="#94a3b8" stop-opacity="0.32"/>
        <stop offset="100%" stop-color="#cbd5e1" stop-opacity="0.18"/>
      </linearGradient>
    </defs>

    <rect width="1000" height="720" fill="${bgFill}"/>
    <rect width="1000" height="720" fill="url(#tgrid)"/>

    <!-- Property Perimeter Fence Line (x=4..85, y=4..96) -->
    <rect x="40" y="28.8" width="810" height="662.4" rx="8"
      fill="none" stroke="${fenceStroke}" stroke-width="2.5" stroke-dasharray="10,6"/>

    ${zonesSvg}
    ${dockSvg}

    <!-- Flight Trajectory -->
    <polyline points="${pathPts}" fill="none" stroke="#38bdf8" stroke-opacity="0.45"
      stroke-width="2" stroke-dasharray="5,5"/>

    ${detsSvg}
    ${droneSvg}
    ${fogOverlay}
    ${nightTint}

    <!-- Compass -->
    <g transform="translate(956, 46)">
      <circle r="18" fill="rgba(6,10,17,0.75)" stroke="#334155" stroke-width="1"/>
      <polygon points="0,-13 4,-2 -4,-2" fill="#38bdf8"/>
      <text y="11" text-anchor="middle" fill="#cbd5e1" font-size="9" font-family="ui-monospace, monospace">N</text>
    </g>
  </svg>`;
}
