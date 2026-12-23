import { renderPropertyMap } from "./map_renderer.js";
import { renderAblationChart, renderFpComparisonChart } from "./charts.js";

const state = {
  propertyMap: null,
  missions: [],
  missionId: "daily_perimeter_24h",
  mode: "context_agent",
  bundle: null,
  frameIdx: 0,
  viewMode: "auto",
  showZones: true,
  alertFilter: "all",
  playing: false,
  playTimer: null,
  geminiKey: "",
  stagedFrames: [],
  experiments: null,
  chatHistory: [],
};

const $ = (id) => document.getElementById(id);

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.remove("show"), 3200);
}

function headers(extra = {}) {
  const h = { "Content-Type": "application/json", ...extra };
  if (state.geminiKey) h["X-Gemini-Api-Key"] = state.geminiKey;
  return h;
}

async function api(url, opts = {}) {
  const res = await fetch(url, { ...opts, headers: headers(opts.headers) });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`${res.status}: ${txt}`);
  }
  return res.json();
}

function sevColor(sev) {
  return (
    {
      CRITICAL: "#ef4444",
      HIGH: "#f97316",
      MEDIUM: "#f59e0b",
      LOW: "#38bdf8",
      INFO: "#22c55e",
    }[sev] || "#64748b"
  );
}

function frameIdToIndex(fid) {
  if (!state.bundle) return -1;
  return state.bundle.frames.findIndex((f) => f.frame_id === fid);
}

function jumpToFrame(fid) {
  const idx = frameIdToIndex(fid);
  if (idx >= 0) {
    state.frameIdx = idx;
    switchTab("command");
    renderCommandCenter();
  }
}

function switchTab(tabId) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabId);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tabId}`);
  });
  if (tabId === "index") runSearch();
  if (tabId === "eval" && !state.experiments) loadExperiments();
}

function stopPlayback() {
  state.playing = false;
  if (state.playTimer) {
    clearInterval(state.playTimer);
    state.playTimer = null;
  }
  $("playBtn").textContent = "▶ Play Mission";
}

function togglePlayback() {
  if (state.playing) {
    stopPlayback();
    return;
  }
  state.playing = true;
  $("playBtn").textContent = "⏸ Pause";
  const delay = Number($("speedSelect").value || 950);
  state.playTimer = setInterval(() => {
    if (!state.bundle || !state.bundle.frames.length) return;
    if (state.frameIdx < state.bundle.frames.length - 1) {
      state.frameIdx++;
    } else {
      stopPlayback();
      return;
    }
    renderCommandCenter();
  }, delay);
}

async function init() {
  state.propertyMap = await api("/api/property-map");
  populateZoneSelects();
  await refreshMissionsList();
  await loadMission(state.missionId, state.mode);
  bindEvents();
  updateScaleCalc();
  loadExperiments();
}

function populateZoneSelects() {
  const zones = state.propertyMap?.zones || [];
  const opts = zones.map((z) => `<option value="${esc(z.zone_id)}">${esc(z.name)}</option>`).join("");
  $("filterZone").innerHTML = `<option value="">All Zones</option>${opts}`;
  $("injZone").innerHTML = opts;
  $("uploadZone").innerHTML = opts;
}

async function refreshMissionsList() {
  state.missions = await api("/api/missions");
  $("missionSelect").innerHTML = state.missions
    .map((m) => `<option value="${esc(m.mission_id)}">${esc(m.name)} (${m.frame_count}f)</option>`)
    .join("");
  $("missionSelect").value = state.missionId;
}

async function loadMission(missionId, mode = "context_agent", resetIndex = true) {
  stopPlayback();
  state.missionId = missionId;
  state.mode = mode;
  state.bundle = await api(`/api/missions/${encodeURIComponent(missionId)}?mode=${encodeURIComponent(mode)}`);
  if (resetIndex || state.frameIdx >= state.bundle.frames.length) {
    state.frameIdx = 0;
  }
  renderAll();
  // Seed Q&A chat cleanly on mission change
  if (resetIndex || state.chatHistory.length === 0) {
    state.chatHistory = [
      {
        role: "agent",
        answer: `Ready to answer follow-up questions on "${state.bundle.name}". Try asking what objects appeared, which vehicle returned twice, or why specific alerts were suppressed.`,
        cited_frames: [],
        mode: "grounded_deterministic",
        reasoning_steps: [],
      },
    ];
    renderChat();
  }
}

function renderAll() {
  const b = state.bundle;
  if (!b) return;
  const s = b.stats;

  $("missionSummary").textContent = b.one_sentence_summary;
  const srcSet = [...new Set(b.frames.map((f) => f.perception_source))];
  const srcLabel = srcSet.includes("gemini_vlm")
    ? "Live Gemini VLM"
    : srcSet.includes("client_heuristic")
    ? "Uploaded Signal Heuristic"
    : "Simulated Structured";
  $("sourcePill").textContent = srcLabel;

  const isBaseline = state.mode !== "context_agent";
  $("baselineNotice").style.display = isBaseline ? "flex" : "none";
  if (isBaseline) {
    $("baselineNoticeText").textContent =
      state.mode === "baseline_keyword"
        ? "Comparing Baseline A (Keyword Rules): no geofence, no temporal memory, no false-positive suppression. Notice the alert storm below."
        : "Comparing Baseline B (Geofence + Time): adds zone/hour checks, but misses cross-frame repeat visits, dwell loitering, and guard/noise suppression.";
  }

  $("kpiFrames").textContent = s.frame_count;
  $("kpiFramesSub").textContent = `${s.zones_covered.length} zones covered`;
  $("kpiAlerts").textContent = s.total_alerts;
  $("kpiAlertsSub").textContent = `${s.critical_alerts} critical · ${s.high_alerts} high`;
  $("kpiSuppressed").textContent = s.suppressed_count;
  $("kpiSuppressedSub").textContent = `${s.suppression_rate_pct}% noise filtered`;
  $("kpiEntities").textContent = s.tracked_entities;
  $("kpiEntitiesSub").textContent = `${s.repeat_entities} repeat visitor(s)`;
  $("kpiLatency").textContent = `${b.avg_latency_ms.toFixed(2)}ms`;

  $("badgeIndex").textContent = s.frame_count;
  $("badgeMemory").textContent = s.tracked_entities;
  $("indexMetaChip").textContent = s.index
    ? `${s.index.indexed_frames} frames · ${s.index.vocabulary_terms} vocab terms`
    : "Baseline (no index)";

  renderCommandCenter();
  renderEntities();
  if ($("tab-index").classList.contains("active")) runSearch();
}

function renderCommandCenter() {
  const b = state.bundle;
  if (!b || !b.frames.length) return;
  const f = b.frames[state.frameIdx];
  const tel = f.telemetry;

  $("frameHeaderTitle").textContent = `Frame ${f.frame_id} · ${f.clock_time}`;
  const sevBadge = $("frameHeaderSev");
  sevBadge.textContent = f.max_severity;
  sevBadge.className = `sev sev-${f.max_severity}`;
  $("frameZoneChip").textContent = f.zone_name;
  $("playbackCounter").textContent = `Frame ${state.frameIdx + 1} / ${b.frames.length}`;

  // Map or real uploaded image
  if (f.image_data_url) {
    $("mapSvgHost").style.display = "none";
    $("uploadImgHost").style.display = "block";
    $("uploadImgHost").src = f.image_data_url;
  } else {
    $("mapSvgHost").style.display = "block";
    $("uploadImgHost").style.display = "none";
    const entitiesByFrame = {};
    entitiesByFrame[f.frame_id] = f.entity_ids || [];
    $("mapSvgHost").innerHTML = renderPropertyMap({
      propertyMap: state.propertyMap,
      frames: b.frames,
      currentIndex: state.frameIdx,
      viewMode: state.viewMode,
      showZones: state.showZones,
      entitiesByFrame,
    });
  }

  $("hudTopLeft").textContent = `${tel.drone_id} · ${f.clock_time} · ${tel.sensor_mode.toUpperCase()} · ${tel.weather.toUpperCase()}`;
  const hr = $("hudTopRight");
  hr.textContent = `ALT ${tel.altitude_m.toFixed(0)}m · BAT ${tel.battery_pct.toFixed(0)}% · VIS ${(tel.visibility * 100).toFixed(0)}%`;
  hr.className = tel.battery_pct <= 20 || f.max_severity === "CRITICAL" ? "hud-chip alert" : "hud-chip";

  // Timeline scrubber
  $("timelineStrip").innerHTML = b.frames
    .map((fr, idx) => {
      const h = Math.max(18, Math.round(fr.threat_score));
      const col = sevColor(fr.max_severity);
      return `<div class="tl-bar ${idx === state.frameIdx ? "active" : ""}"
        data-idx="${idx}"
        title="${esc(fr.frame_id)} ${esc(fr.clock_time)} · ${esc(fr.max_severity)} (${fr.threat_score})"
        style="height:${h}%;background:${col};"></div>`;
    })
    .join("");
  $("timelineStrip")
    .querySelectorAll(".tl-bar")
    .forEach((el) => {
      el.addEventListener("click", () => {
        stopPlayback();
        state.frameIdx = Number(el.dataset.idx);
        renderCommandCenter();
      });
    });

  // Telemetry grid
  const batColor = tel.battery_pct <= 20 ? "#ef4444" : tel.battery_pct <= 40 ? "#f59e0b" : "#22c55e";
  $("telemetryGrid").innerHTML = `
    <div class="tel-cell"><div class="tel-k">Coordinates</div><div class="tel-v">${tel.pos_x.toFixed(0)}m, ${tel.pos_y.toFixed(0)}m</div></div>
    <div class="tel-cell"><div class="tel-k">Altitude / Speed</div><div class="tel-v">${tel.altitude_m.toFixed(0)}m · ${tel.speed_mps.toFixed(1)}m/s</div></div>
    <div class="tel-cell"><div class="tel-k">Battery</div><div class="tel-v" style="color:${batColor}">${tel.battery_pct.toFixed(0)}%</div><div class="bar-track"><div class="bar-fill" style="width:${tel.battery_pct}%;background:${batColor}"></div></div></div>
    <div class="tel-cell"><div class="tel-k">Wind / HDOP</div><div class="tel-v">${tel.wind_mps.toFixed(1)}m/s · ${tel.gps_hdop.toFixed(1)}</div></div>
    <div class="tel-cell"><div class="tel-k">Light / Vis</div><div class="tel-v">${tel.lux.toFixed(0)}lx · ${(tel.visibility * 100).toFixed(0)}%</div></div>
    <div class="tel-cell"><div class="tel-k">Dock / Gate</div><div class="tel-v">${tel.dock_status} · ${tel.gate_open ? "OPEN" : "LOCK"}</div></div>
  `;

  $("frameLogEntry").textContent = f.log_entry;
  $("frameEnrichedDesc").textContent = f.enriched_description;
  const t = f.stage_timings_ms || {};
  $("stageTimingRow").innerHTML = Object.entries(t)
    .map(([k, v]) => `<span class="chip">${k.replace("_ms", "")}: ${Number(v).toFixed(3)}ms</span>`)
    .join("") + `<span class="chip">source: ${esc(f.perception_source)}</span>`;

  $("frameAlertCounts").textContent = `${f.alerts.length} active · ${f.suppressed_events.length} suppressed`;
  const decItems = [
    ...f.alerts.map((a) => renderAlertCard(a, false)),
    ...f.suppressed_events.map((s) => renderAlertCard(s, true)),
  ];
  $("frameDecisionsList").innerHTML = decItems.length
    ? decItems.join("")
    : `<div class="small faint" style="padding:10px 0;">No anomalies or suppressed noise on this frame — routine clear observation.</div>`;

  renderMissionAlertStream();
}

function renderAlertCard(a, isSuppressed) {
  const cls = isSuppressed ? "SUPPRESSED" : a.severity;
  const traces = (a.rule_trace || []).map((t) => `<span class="chip">${esc(t)}</span>`).join("");
  const entChips = (a.entity_ids || []).map((e) => `<span class="chip" style="color:#7dd3fc;">${esc(e)}</span>`).join("");
  return `
    <div class="alert-item sev-border-${cls}" data-jump="${esc(a.frame_id)}">
      <div class="alert-meta">
        <div class="flex-wrap">
          <span class="sev sev-${cls}">${isSuppressed ? "SUPPRESSED" : a.severity}</span>
          <span class="alert-title">${esc(a.title)}</span>
        </div>
        <span class="mono small muted">${esc(a.frame_id)} · ${esc(a.clock_time)} · ${esc(a.rule_id)}</span>
      </div>
      <div class="alert-msg">${esc(a.message)}</div>
      ${
        isSuppressed && a.suppression_reason
          ? `<div class="small faint mt-8">Reason: ${esc(a.suppression_reason)}</div>`
          : `<div class="alert-rec"><strong>Action:</strong> ${esc(a.recommendation)}</div>`
      }
      <div class="trace-chips">${entChips}${traces}</div>
    </div>`;
}

function renderMissionAlertStream() {
  const b = state.bundle;
  if (!b) return;
  let items = [];
  let supMode = false;
  if (state.alertFilter === "suppressed") {
    items = b.suppressed_alerts;
    supMode = true;
  } else if (state.alertFilter === "CRITICAL" || state.alertFilter === "HIGH") {
    items = b.alerts.filter((a) => a.severity === state.alertFilter);
  } else if (state.alertFilter === "safety") {
    items = b.alerts.filter((a) => a.category === "safety" || a.category === "telemetry");
  } else {
    items = b.alerts;
  }

  $("missionAlertsStream").innerHTML = items.length
    ? items.map((a) => renderAlertCard(a, supMode)).join("")
    : `<div class="small faint" style="padding:10px;">No alerts match this filter.</div>`;

  $("missionAlertsStream")
    .querySelectorAll("[data-jump]")
    .forEach((el) => el.addEventListener("click", () => jumpToFrame(el.dataset.jump)));
}

async function runSearch() {
  if (!state.bundle) return;
  if (state.mode !== "context_agent") {
    $("searchStatusLine").textContent = "Switch Engine back to Proposed C (Context Agent) to query the SQLite FTS5 hybrid index.";
    $("searchResultsList").innerHTML = "";
    return;
  }
  const payload = {
    mission_id: state.missionId,
    query: $("searchQuery").value.trim(),
    object_class: $("filterClass").value || null,
    zone_id: $("filterZone").value || null,
    severity: $("filterSev").value || null,
    start_time: $("filterStart").value || null,
    end_time: $("filterEnd").value || null,
    limit: 50,
  };
  const t0 = performance.now();
  const rows = await api("/api/search", { method: "POST", body: JSON.stringify(payload) });
  const dt = (performance.now() - t0).toFixed(1);
  $("searchStatusLine").textContent = `${rows.length} matching frame(s) returned in ${dt} ms via FTS5 BM25 + TF-IDF Cosine RRF.`;
  $("searchResultsList").innerHTML = rows.length
    ? rows
        .map(
          (r) => `
      <div class="alert-item sev-border-${r.max_severity}" data-jump="${esc(r.frame_id)}">
        <div class="alert-meta">
          <div class="flex-wrap">
            <span class="sev sev-${r.max_severity}">${r.max_severity}</span>
            <strong>${esc(r.frame_id)} · ${esc(r.clock_time)} · ${esc(r.zone_name)}</strong>
            <span class="chip mono">score ${(r.score * 100).toFixed(0)}%</span>
          </div>
          <button class="btn btn-sm" type="button">Inspect →</button>
        </div>
        <div class="alert-msg">${esc(r.log_entry)}</div>
        <div class="small muted mt-8">${esc(r.enriched_description)}</div>
        <div class="trace-chips">
          ${r.match_reasons.map((m) => `<span class="chip">${esc(m)}</span>`).join("")}
          ${r.entity_ids.map((e) => `<span class="chip" style="color:#7dd3fc;">${esc(e)}</span>`).join("")}
        </div>
      </div>`
        )
        .join("")
    : `<div class="small faint" style="padding:14px;">No indexed frames matched your filters.</div>`;

  $("searchResultsList")
    .querySelectorAll("[data-jump]")
    .forEach((el) => el.addEventListener("click", () => jumpToFrame(el.dataset.jump)));
}

function renderEntities() {
  const ents = state.bundle?.entities || [];
  if (!ents.length) {
    $("entityGrid").innerHTML = `<div class="small faint">No tracked entities in this mission.</div>`;
    return;
  }
  $("entityGrid").innerHTML = ents
    .map((e) => {
      const visits = (e.visit_history || [])
        .map(
          (v) =>
            `<span class="chip chip-click" data-jump="${esc(v.frame_id)}">Visit #${v.visit}: ${esc(v.zone_name)} ${esc(v.clock_time)} [${esc(v.frame_id)}]</span>`
        )
        .join("");
      const riskCol = e.risk_score >= 50 ? "#ef4444" : e.risk_score >= 25 ? "#f59e0b" : "#22c55e";
      return `
        <div class="entity-card ${e.is_repeat_visitor ? "repeat" : ""}">
          <div class="flex-between">
            <div>
              <span class="chip mono" style="color:#7dd3fc;">${esc(e.entity_id)}</span>
              <strong style="margin-left:6px;">${esc(e.canonical_label)}</strong>
            </div>
            ${
              e.is_repeat_visitor
                ? `<span class="sev sev-MEDIUM">REPEAT ×${e.visit_count}</span>`
                : e.authorized
                ? `<span class="sev sev-INFO">AUTHORIZED</span>`
                : `<span class="sev sev-LOW">${esc(e.obj_class)}</span>`
            }
          </div>
          <div class="tel-grid" style="margin:0;">
            <div class="tel-cell"><div class="tel-k">Visits / Frames</div><div class="tel-v">${e.visit_count} / ${e.total_frames}</div></div>
            <div class="tel-cell"><div class="tel-k">Max Dwell</div><div class="tel-v">${e.max_dwell_sec}s</div></div>
            <div class="tel-cell"><div class="tel-k">Avg Conf</div><div class="tel-v">${Math.round(e.avg_confidence * 100)}%</div></div>
          </div>
          <div class="small muted">Seen: <span class="mono">${esc(e.first_seen_time)} → ${esc(e.last_seen_time)}</span> · Zones: ${e.zones_visited.map(esc).join(" → ")}</div>
          <div>
            <div class="flex-between small faint"><span>Risk Score</span><span class="mono">${e.risk_score}/100</span></div>
            <div class="bar-track"><div class="bar-fill" style="width:${e.risk_score}%;background:${riskCol}"></div></div>
          </div>
          <div class="trace-chips">${visits}</div>
        </div>`;
    })
    .join("");

  $("entityGrid")
    .querySelectorAll("[data-jump]")
    .forEach((el) => el.addEventListener("click", () => jumpToFrame(el.dataset.jump)));
}

function renderChat() {
  $("chatBox").innerHTML = state.chatHistory
    .map((m) => {
      if (m.role === "user") return `<div class="msg msg-user">${esc(m.text)}</div>`;
      const cites = (m.cited_frames || [])
        .map(
          (c) =>
            `<span class="chip chip-click" data-jump="${esc(c.frame_id)}">[${esc(c.frame_id)} · ${esc(c.clock_time)}] ${esc(c.zone_name)}</span>`
        )
        .join("");
      const trace = (m.reasoning_steps || [])
        .map((s) => `<div class="small faint">• ${esc(s)}</div>`)
        .join("");
      return `
        <div class="msg msg-agent">
          <div>${esc(m.answer)}</div>
          ${cites ? `<div class="trace-chips mt-8">${cites}</div>` : ""}
          ${trace ? `<details class="mt-8"><summary class="small faint" style="cursor:pointer;">View agent reasoning trace (${esc(m.mode)})</summary><div class="mt-8">${trace}</div></details>` : ""}
        </div>`;
    })
    .join("");

  $("chatBox").scrollTop = $("chatBox").scrollHeight;
  $("chatBox")
    .querySelectorAll("[data-jump]")
    .forEach((el) => el.addEventListener("click", () => jumpToFrame(el.dataset.jump)));
}

async function sendQA(questionText) {
  const q = (questionText ?? $("qaInput").value).trim();
  if (!q) return;
  $("qaInput").value = "";
  state.chatHistory.push({ role: "user", text: q });
  renderChat();
  try {
    const res = await api("/api/qa", {
      method: "POST",
      body: JSON.stringify({ mission_id: state.missionId, question: q }),
    });
    $("qaModePill").textContent = res.mode === "gemini_synthesized" ? "Gemini Synthesized" : "Deterministic Grounded";
    state.chatHistory.push({ role: "agent", ...res });
    renderChat();
  } catch (err) {
    state.chatHistory.push({ role: "agent", answer: `Error querying agent: ${err.message}`, cited_frames: [] });
    renderChat();
  }
}

async function injectPreset(presetKey) {
  try {
    state.bundle = await api("/api/inject", {
      method: "POST",
      body: JSON.stringify({ mission_id: state.missionId, preset: presetKey }),
    });
    state.mode = "context_agent";
    $("modeSelect").value = "context_agent";
    state.frameIdx = state.bundle.frames.length - 1;
    await refreshMissionsList();
    renderAll();
    switchTab("command");
    showToast(`Injected '${presetKey}' & re-indexed mission (${state.bundle.frames.length} frames)`);
  } catch (err) {
    showToast(`Injection failed: ${err.message}`);
  }
}

async function injectCustom() {
  const payload = {
    mission_id: state.missionId,
    label: $("injLabel").value.trim(),
    obj_class: $("injClass").value,
    zone_id: $("injZone").value,
    clock_time: $("injTime").value || "01:30",
    confidence: Number($("injConf").value || 0.9),
    dwell_repeat_frames: Number($("injFrames").value || 1),
    authorized: $("injAuth").checked,
    motion_state: $("injClass").value === "person" ? "pacing" : "stationary",
  };
  try {
    state.bundle = await api("/api/inject", { method: "POST", body: JSON.stringify(payload) });
    state.mode = "context_agent";
    $("modeSelect").value = "context_agent";
    state.frameIdx = state.bundle.frames.length - 1;
    await refreshMissionsList();
    renderAll();
    switchTab("command");
    showToast(`Custom event injected & indexed (${state.bundle.frames.length} frames)`);
  } catch (err) {
    showToast(`Injection failed: ${err.message}`);
  }
}

// Client-side Canvas frame sampling & signal analysis (zero server ffmpeg needed)
function analyzeCanvasPixels(canvas, prevData) {
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  const w = 96;
  const h = 54;
  const tmp = document.createElement("canvas");
  tmp.width = w;
  tmp.height = h;
  const tctx = tmp.getContext("2d", { willReadFrequently: true });
  tctx.drawImage(canvas, 0, 0, w, h);
  const img = tctx.getImageData(0, 0, w, h).data;
  let sumLum = 0;
  let diffSum = 0;
  let rTot = 0, gTot = 0, bTot = 0;
  const n = w * h;
  for (let i = 0; i < img.length; i += 4) {
    const r = img[i], g = img[i + 1], b = img[i + 2];
    rTot += r; gTot += g; bTot += b;
    sumLum += (0.299 * r + 0.587 * g + 0.114 * b) / 255;
    if (prevData) {
      diffSum += (Math.abs(r - prevData[i]) + Math.abs(g - prevData[i + 1]) + Math.abs(b - prevData[i + 2])) / (255 * 3);
    }
  }
  const brightness = sumLum / n;
  const motion = prevData ? Math.min(1, (diffSum / n) * 5.0) : 0;
  const rAvg = rTot / n, gAvg = gTot / n, bAvg = bTot / n;
  const palette = [];
  if (brightness < 0.25) palette.push("dark-night");
  else if (rAvg > gAvg + 18 && rAvg > bAvg + 18) palette.push("warm-amber/red");
  else if (bAvg > rAvg + 15) palette.push("cool-blue");
  else if (gAvg > rAvg + 12) palette.push("foliage-green");
  else palette.push("neutral-slate");
  return { brightness: Number(brightness.toFixed(3)), motion_score: Number(motion.toFixed(3)), dominant_colors: palette, raw: img };
}

async function handleFileSelect(files) {
  state.stagedFrames = [];
  $("uploadThumbs").innerHTML = "";
  if (!files || !files.length) return;
  const first = files[0];
  $("uploadStatus").textContent = "Extracting keyframes in browser...";

  const maxFrames = 10;
  if (first.type.startsWith("video/")) {
    const url = URL.createObjectURL(first);
    const vid = document.createElement("video");
    vid.src = url;
    vid.muted = true;
    await new Promise((res, rej) => {
      vid.onloadedmetadata = res;
      vid.onerror = rej;
    });
    const dur = vid.duration || 10;
    const count = Math.min(maxFrames, Math.max(3, Math.floor(dur / 2)));
    const canvas = document.createElement("canvas");
    const scale = Math.min(1, 640 / (vid.videoWidth || 640));
    canvas.width = Math.round((vid.videoWidth || 640) * scale);
    canvas.height = Math.round((vid.videoHeight || 360) * scale);
    const ctx = canvas.getContext("2d");
    let prev = null;
    for (let i = 0; i < count; i++) {
      const t = (dur * i) / Math.max(1, count - 1);
      vid.currentTime = Math.min(dur - 0.05, t);
      await new Promise((res) => (vid.onseeked = res));
      ctx.drawImage(vid, 0, 0, canvas.width, canvas.height);
      const dataUrl = canvas.toDataURL("image/jpeg", 0.78);
      const sig = analyzeCanvasPixels(canvas, prev);
      prev = sig.raw;
      const mins = Math.floor(t / 60);
      const secs = Math.floor(t % 60);
      state.stagedFrames.push({
        filename: `${first.name}#${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`,
        timestamp_sec: Math.round(t),
        clock_time: `12:${String(Math.min(59, i * 2)).padStart(2, "0")}`,
        image_data_url: dataUrl,
        brightness: sig.brightness,
        motion_score: sig.motion_score,
        dominant_colors: sig.dominant_colors,
      });
    }
    URL.revokeObjectURL(url);
  } else {
    let prev = null;
    for (let i = 0; i < Math.min(maxFrames, files.length); i++) {
      const file = files[i];
      const dataUrl = await new Promise((res) => {
        const r = new FileReader();
        r.onload = () => res(r.result);
        r.readAsDataURL(file);
      });
      const imgEl = new Image();
      imgEl.src = dataUrl;
      await new Promise((res) => (imgEl.onload = res));
      const canvas = document.createElement("canvas");
      const scale = Math.min(1, 640 / (imgEl.width || 640));
      canvas.width = Math.round((imgEl.width || 640) * scale);
      canvas.height = Math.round((imgEl.height || 360) * scale);
      canvas.getContext("2d").drawImage(imgEl, 0, 0, canvas.width, canvas.height);
      const sig = analyzeCanvasPixels(canvas, prev);
      prev = sig.raw;
      state.stagedFrames.push({
        filename: file.name,
        timestamp_sec: i * 15,
        clock_time: `12:${String(Math.min(59, i)).padStart(2, "0")}`,
        image_data_url: canvas.toDataURL("image/jpeg", 0.78),
        brightness: sig.brightness,
        motion_score: sig.motion_score,
        dominant_colors: sig.dominant_colors,
      });
    }
  }

  $("uploadStatus").textContent = `Ready: ${state.stagedFrames.length} keyframe(s) extracted with brightness & motion metrics.`;
  $("uploadThumbs").innerHTML = state.stagedFrames
    .map(
      (f) => `<div style="border:1px solid var(--border);border-radius:5px;overflow:hidden;width:82px;">
        <img src="${f.image_data_url}" style="width:82px;height:48px;object-fit:cover;display:block;"/>
        <div class="mono" style="font-size:9px;padding:2px 4px;background:#0a1220;">m=${f.motion_score.toFixed(2)}</div>
      </div>`
    )
    .join("");
  $("analyzeUploadBtn").disabled = false;
}

async function submitUploadMission() {
  if (!state.stagedFrames.length) return;
  $("analyzeUploadBtn").disabled = true;
  $("uploadStatus").textContent = "Processing frames through SentinelDock backend...";
  try {
    const bundle = await api("/api/upload-mission", {
      method: "POST",
      body: JSON.stringify({
        mission_name: $("uploadMissionName").value.trim() || "Uploaded Clip",
        zone_id: $("uploadZone").value,
        use_gemini: $("useGeminiUpload").checked,
        frames: state.stagedFrames,
      }),
    });
    await refreshMissionsList();
    state.missionId = bundle.mission_id;
    $("missionSelect").value = bundle.mission_id;
    state.mode = "context_agent";
    $("modeSelect").value = "context_agent";
    state.bundle = bundle;
    state.frameIdx = 0;
    renderAll();
    switchTab("command");
    showToast(`Uploaded mission processed (${bundle.frames.length} keyframes indexed)`);
  } catch (err) {
    $("uploadStatus").textContent = `Upload failed: ${err.message}`;
  } finally {
    $("analyzeUploadBtn").disabled = false;
  }
}

async function loadExperiments() {
  try {
    const data = await api("/api/experiments");
    state.experiments = data;
    $("ablationChartHost").innerHTML = renderAblationChart(data.variants);
    $("fpChartHost").innerHTML = renderFpComparisonChart(data.variants);
    $("evalSummaryPill").textContent = `${data.total_frames} frames · ${data.fp_reduction_vs_baseline_a_pct}% FP reduction`;
    $("evalDisclosure").textContent = data.benchmark_note;

    $("evalTable").innerHTML = `
      <thead>
        <tr>
          <th>Variant</th><th>Precision</th><th>Recall</th><th>F1</th>
          <th>FP</th><th>FN</th><th>Active Alerts</th><th>Suppressed</th><th>Repeat ID</th><th>Latency/f</th>
        </tr>
      </thead>
      <tbody>
        ${data.variants
          .map(
            (v, i) => `<tr class="${i === 2 ? "highlight" : ""}">
            <td><strong>${esc(v.label)}</strong></td>
            <td class="mono">${(v.precision * 100).toFixed(1)}%</td>
            <td class="mono">${(v.recall * 100).toFixed(1)}%</td>
            <td class="mono"><strong>${(v.f1 * 100).toFixed(1)}%</strong></td>
            <td class="mono">${v.fp}</td>
            <td class="mono">${v.fn}</td>
            <td class="mono">${v.total_active_alerts}</td>
            <td class="mono">${v.total_suppressed}</td>
            <td class="mono">${esc(v.repeat_alert_caught)}</td>
            <td class="mono">${v.avg_latency_ms_per_frame.toFixed(3)}ms</td>
          </tr>`
          )
          .join("")}
      </tbody>`;

    const ret = data.retrieval;
    $("retrievalPill").textContent = `Hit@3: ${(ret.hit_rate_at_3 * 100).toFixed(0)}% · ${ret.avg_query_latency_ms.toFixed(2)}ms avg`;
    $("retrievalTable").innerHTML = `
      <thead><tr><th>Query</th><th>Top-3 Retrieved</th><th>Hit@3</th><th>Latency</th></tr></thead>
      <tbody>
        ${ret.details
          .map(
            (d) => `<tr>
            <td>${esc(d.query)}</td>
            <td class="mono small">${d.top3.map(esc).join(", ")}</td>
            <td><span class="sev ${d.hit_at_3 ? "sev-INFO" : "sev-CRITICAL"}">${d.hit_at_3 ? "HIT" : "MISS"}</span></td>
            <td class="mono">${d.latency_ms.toFixed(2)}ms</td>
          </tr>`
          )
          .join("")}
      </tbody>`;

    const adv = data.adversarial_probes || [];
    $("advTable").innerHTML = `
      <thead><tr><th>Edge-Case Probe</th><th>Expected</th><th>Observed</th><th>Status</th><th>Takeaway / Mitigation</th></tr></thead>
      <tbody>
        ${adv
          .map(
            (p) => `<tr>
            <td><strong>${esc(p.probe)}</strong></td>
            <td class="small muted">${esc(p.expected)}</td>
            <td class="mono small">${esc(p.observed)}</td>
            <td><span class="sev ${p.status === "PASS" ? "sev-INFO" : p.status === "FAIL" ? "sev-CRITICAL" : "sev-MEDIUM"}">${esc(p.status)}</span></td>
            <td class="small muted">${esc(p.takeaway)}</td>
          </tr>`
          )
          .join("")}
      </tbody>`;
  } catch (err) {
    $("evalDisclosure").textContent = `Could not load experiments: ${err.message}`;
  }
}

function updateScaleCalc() {
  const drones = Number($("sldDrones").value);
  const fps = Number($("sldFps").value);
  const escPct = Number($("sldEsc").value);
  const retDays = Number($("sldRet").value);

  $("lblDrones").textContent = drones;
  $("lblFps").textContent = fps.toFixed(1);
  $("lblEsc").textContent = `${escPct}%`;
  $("lblRet").textContent = retDays;

  const framesPerDroneDay = 6 * 3600 * fps;
  const totalFramesDay = drones * framesPerDroneDay;
  const vlmCallsDay = Math.round(totalFramesDay * (escPct / 100));
  const dailyVlmUsd = vlmCallsDay * 0.00015;
  const naiveVlmUsd = totalFramesDay * 0.00015;
  const savedPct = Math.round((1 - dailyVlmUsd / Math.max(0.01, naiveVlmUsd)) * 100);
  const storageGb = (totalFramesDay * retDays * (120 + 1.5)) / (1024 * 1024);
  const bandwidthMbps = (drones * fps * 120 * 8) / 1000;

  let tier = "Prototype Tier: Single FastAPI node + SQLite FTS5 + local disk/S3 frames.";
  if (drones >= 250) {
    tier = "Enterprise Fleet Tier: Kafka/Redpanda telemetry bus → Edge Tier-1 CV (Jetson/Dock) → Autoscaled VLM workers → ClickHouse/Timescale + Qdrant vector cluster + S3 lifecycle tiering.";
  } else if (drones >= 25) {
    tier = "Growth Fleet Tier: Redis Streams ingestion → Dedicated worker pool → Postgres + pgvector + TimescaleDB hypertables + S3 frame archive.";
  }

  $("scaleOutputs").innerHTML = `
    <div class="tel-cell"><div class="tel-k">Frames / Day</div><div class="tel-v">${(totalFramesDay / 1e6 >= 1 ? (totalFramesDay / 1e6).toFixed(2) + "M" : Math.round(totalFramesDay).toLocaleString())}</div></div>
    <div class="tel-cell"><div class="tel-k">VLM Cost / Day</div><div class="tel-v" style="color:var(--emerald)">$${dailyVlmUsd >= 1000 ? (dailyVlmUsd / 1000).toFixed(1) + "k" : dailyVlmUsd.toFixed(0)}</div><div class="small faint">${savedPct}% saved vs 100%</div></div>
    <div class="tel-cell"><div class="tel-k">Hot Storage (${retDays}d)</div><div class="tel-v">${storageGb >= 1024 ? (storageGb / 1024).toFixed(1) + " TB" : storageGb.toFixed(0) + " GB"}</div></div>
    <div class="tel-cell"><div class="tel-k">Peak Ingest</div><div class="tel-v">${bandwidthMbps >= 1000 ? (bandwidthMbps / 1000).toFixed(2) + " Gbps" : bandwidthMbps.toFixed(0) + " Mbps"}</div></div>
  `;
  $("scaleArchTier").textContent = tier;
}

function bindEvents() {
  $("missionSelect").addEventListener("change", (e) => loadMission(e.target.value, state.mode, true));
  $("modeSelect").addEventListener("change", (e) => loadMission(state.missionId, e.target.value, false));
  $("backToAgentBtn").addEventListener("click", () => {
    $("modeSelect").value = "context_agent";
    loadMission(state.missionId, "context_agent", false);
  });

  document.querySelectorAll(".tab-btn").forEach((b) =>
    b.addEventListener("click", () => switchTab(b.dataset.tab))
  );

  $("viewAutoBtn").addEventListener("click", () => {
    state.viewMode = "auto";
    $("viewAutoBtn").classList.add("btn-active");
    $("viewThermalBtn").classList.remove("btn-active");
    renderCommandCenter();
  });
  $("viewThermalBtn").addEventListener("click", () => {
    state.viewMode = "thermal";
    $("viewThermalBtn").classList.add("btn-active");
    $("viewAutoBtn").classList.remove("btn-active");
    renderCommandCenter();
  });
  $("toggleZonesBtn").addEventListener("click", () => {
    state.showZones = !state.showZones;
    $("toggleZonesBtn").classList.toggle("btn-active", state.showZones);
    renderCommandCenter();
  });

  $("prevFrameBtn").addEventListener("click", () => {
    stopPlayback();
    state.frameIdx = Math.max(0, state.frameIdx - 1);
    renderCommandCenter();
  });
  $("nextFrameBtn").addEventListener("click", () => {
    stopPlayback();
    state.frameIdx = Math.min(state.bundle.frames.length - 1, state.frameIdx + 1);
    renderCommandCenter();
  });
  $("playBtn").addEventListener("click", togglePlayback);
  $("speedSelect").addEventListener("change", () => {
    if (state.playing) {
      stopPlayback();
      togglePlayback();
    }
  });

  document.querySelectorAll("[data-af]").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.alertFilter = btn.dataset.af;
      document.querySelectorAll("[data-af]").forEach((b) => b.classList.toggle("btn-active", b === btn));
      renderMissionAlertStream();
    })
  );

  $("runSearchBtn").addEventListener("click", runSearch);
  $("searchQuery").addEventListener("keydown", (e) => {
    if (e.key === "Enter") runSearch();
  });
  $("clearSearchBtn").addEventListener("click", () => {
    $("searchQuery").value = "";
    $("filterClass").value = "";
    $("filterZone").value = "";
    $("filterSev").value = "";
    $("filterStart").value = "";
    $("filterEnd").value = "";
    runSearch();
  });
  document.querySelectorAll("[data-sq]").forEach((chip) =>
    chip.addEventListener("click", () => {
      $("searchQuery").value = chip.dataset.sq;
      runSearch();
    })
  );

  $("qaSendBtn").addEventListener("click", () => sendQA());
  $("qaInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") sendQA();
  });
  document.querySelectorAll("[data-qa]").forEach((btn) =>
    btn.addEventListener("click", () => sendQA(btn.dataset.qa))
  );

  document.querySelectorAll("[data-preset]").forEach((btn) =>
    btn.addEventListener("click", () => injectPreset(btn.dataset.preset))
  );
  $("injectCustomBtn").addEventListener("click", injectCustom);
  $("resetMissionBtn").addEventListener("click", async () => {
    try {
      state.bundle = await api(`/api/missions/${encodeURIComponent(state.missionId)}/reset`, { method: "POST" });
      state.frameIdx = 0;
      await refreshMissionsList();
      renderAll();
      showToast("Mission reset to baseline.");
    } catch {
      showToast("Custom uploaded missions cannot be reset.");
    }
  });

  $("uploadInput").addEventListener("change", (e) => handleFileSelect(e.target.files));
  $("analyzeUploadBtn").addEventListener("click", submitUploadMission);

  ["sldDrones", "sldFps", "sldEsc", "sldRet"].forEach((id) =>
    $(id).addEventListener("input", updateScaleCalc)
  );

  // Settings Modal
  $("settingsBtn").addEventListener("click", () => {
    $("geminiKeyInput").value = state.geminiKey;
    $("settingsModal").classList.add("open");
  });
  $("closeSettingsBtn").addEventListener("click", () => $("settingsModal").classList.remove("open"));
  $("saveKeyBtn").addEventListener("click", () => {
    state.geminiKey = $("geminiKeyInput").value.trim();
    const active = state.geminiKey.length >= 12;
    $("geminiIndicator").style.color = active ? "#22c55e" : "#8ea3c1";
    $("uploadModeBadge").textContent = active ? "Live Gemini VLM Ready" : "Browser Canvas → Heuristic";
    $("useGeminiUpload").checked = active;
    $("settingsModal").classList.remove("open");
    showToast(active ? "Gemini API key set for this browser session." : "Running in local zero-key mode.");
  });
  $("clearKeyBtn").addEventListener("click", () => {
    state.geminiKey = "";
    $("geminiKeyInput").value = "";
    $("geminiIndicator").style.color = "#8ea3c1";
    $("uploadModeBadge").textContent = "Browser Canvas → Heuristic";
    $("useGeminiUpload").checked = false;
    $("settingsModal").classList.remove("open");
    showToast("Gemini API key cleared.");
  });

  // Keyboard navigation on Command Center
  document.addEventListener("keydown", (e) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
    if (!$("tab-command").classList.contains("active")) return;
    if (e.key === "ArrowRight") {
      stopPlayback();
      state.frameIdx = Math.min(state.bundle.frames.length - 1, state.frameIdx + 1);
      renderCommandCenter();
    } else if (e.key === "ArrowLeft") {
      stopPlayback();
      state.frameIdx = Math.max(0, state.frameIdx - 1);
      renderCommandCenter();
    } else if (e.key === " ") {
      e.preventDefault();
      togglePlayback();
    }
  });
}

init().catch((err) => {
  $("missionSummary").textContent = `Startup error: ${err.message}`;
});
