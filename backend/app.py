"""FastAPI application serving SentinelDock API + Tactical Web Dashboard."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.index import HybridFrameIndex
from backend.missions import MissionSpec, get_mission_specs
from backend.pipeline import run_mission_pipeline
from backend.property_map import ZONES, get_zone_center, serialize_property_map
from backend.qa_agent import answer_followup_question
from backend.schemas import (
    Detection,
    FrameInput,
    InjectEventRequest,
    MissionBundle,
    MissionSummary,
    ObjectClass,
    QARequest,
    QAResponse,
    SearchQuery,
    SearchResultItem,
    Telemetry,
    UploadMissionRequest,
    WeatherCondition,
)
from backend.vlm_client import analyze_image_with_gemini, resolve_api_key

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
EVAL_RESULTS_PATH = ROOT_DIR / "eval" / "results.json"

app = FastAPI(
    title="SentinelDock — Drone Security Analyst Agent",
    description="Dual-tier agentic drone telemetry + video analysis, cross-frame memory, hybrid frame indexing, and grounded Q&A.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class MissionStore:
    """In-memory mission registry supporting live re-indexing, injection, and uploads."""

    def __init__(self) -> None:
        self.specs: dict[str, MissionSpec] = get_mission_specs()
        self.raw_frames: dict[str, list[FrameInput]] = {}
        self.bundles: dict[str, MissionBundle] = {}
        self.indices: dict[str, HybridFrameIndex] = {}
        for mid, spec in self.specs.items():
            self.raw_frames[mid] = list(spec.frames)
            self._rebuild(mid)

    def _rebuild(self, mission_id: str, mode: str = "context_agent") -> MissionBundle:
        spec = self.specs[mission_id]
        bundle, idx = run_mission_pipeline(
            mission_id=spec.mission_id,
            name=spec.name,
            description=spec.description,
            date_label=spec.date_label,
            focus_tags=spec.focus_tags,
            raw_frames=self.raw_frames[mission_id],
            mode=mode,
            build_index=True,
        )
        self.bundles[mission_id] = bundle
        assert idx is not None
        self.indices[mission_id] = idx
        return bundle

    def reset_mission(self, mission_id: str) -> MissionBundle:
        base_specs = get_mission_specs()
        if mission_id not in base_specs:
            raise KeyError(mission_id)
        self.specs[mission_id] = base_specs[mission_id]
        self.raw_frames[mission_id] = list(base_specs[mission_id].frames)
        return self._rebuild(mission_id)

    def list_summaries(self) -> list[MissionSummary]:
        out: list[MissionSummary] = []
        for mid, b in self.bundles.items():
            out.append(
                MissionSummary(
                    mission_id=mid,
                    name=b.name,
                    description=b.description,
                    frame_count=len(b.frames),
                    date_label=b.date_label,
                    focus_tags=b.focus_tags,
                    one_sentence_summary=b.one_sentence_summary,
                    total_alerts=b.stats["total_alerts"],
                    critical_alerts=b.stats["critical_alerts"],
                    suppressed_count=b.stats["suppressed_count"],
                    tracked_entities=b.stats["tracked_entities"],
                    repeat_entities=b.stats["repeat_entities"],
                )
            )
        return out

    def get(self, mission_id: str) -> tuple[MissionBundle, HybridFrameIndex]:
        if mission_id not in self.bundles:
            raise KeyError(mission_id)
        return self.bundles[mission_id], self.indices[mission_id]


store = MissionStore()

# Mount static assets
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


INJECTION_PRESETS: dict[str, dict[str, Any]] = {
    "midnight_loiter": {
        "label": "Person (dark hoodie)",
        "obj_class": "person",
        "color": "black",
        "subtype": "person",
        "zone_id": "main_gate",
        "clock_time": "00:45",
        "motion_state": "pacing",
        "authorized": False,
        "confidence": 0.92,
        "dwell_repeat_frames": 3,
        "dwell_step_sec": 55,
        "thermal_signature": "warm",
        "raw_caption": "Unknown person loitering and pacing outside Main Gate keypad at 00:45.",
    },
    "repeat_f150": {
        "label": "Blue Ford F150",
        "obj_class": "vehicle",
        "color": "blue",
        "subtype": "truck",
        "zone_id": "garage",
        "clock_time": "19:30",
        "motion_state": "stationary",
        "authorized": True,
        "confidence": 0.95,
        "dwell_repeat_frames": 1,
        "raw_caption": "Blue Ford F150 returns to Garage bay later in the day.",
        "appearance_tag": "blue_ford_f150_402",
        "make_model": "Ford F150",
        "plate_hint": "MH12-FB-402",
    },
    "fuel_smoke": {
        "label": "Smoke Plume",
        "obj_class": "hazard",
        "color": "gray",
        "subtype": "smoke",
        "zone_id": "fuel_shed",
        "clock_time": "03:12",
        "motion_state": "expanding",
        "authorized": False,
        "confidence": 0.90,
        "thermal_signature": "hot",
        "dwell_repeat_frames": 1,
        "raw_caption": "Thick gray smoke plume detected rising next to Fuel Shed tanks.",
    },
    "low_battery_rtl": {
        "label": "",
        "zone_id": "north_fence",
        "clock_time": "01:15",
        "battery_pct": 11.0,
        "wind_mps": 13.8,
        "dwell_repeat_frames": 1,
        "raw_caption": "Sudden battery drop to 11% with 13.8 m/s wind gusts during North Fence sweep.",
    },
    "tailgate": {
        "label": "Unregistered Gray Sedan",
        "obj_class": "vehicle",
        "color": "gray",
        "subtype": "sedan",
        "zone_id": "main_gate",
        "clock_time": "23:18",
        "motion_state": "entering",
        "authorized": False,
        "gate_open": True,
        "confidence": 0.91,
        "dwell_repeat_frames": 1,
        "raw_caption": "Unregistered gray sedan slips through open Main Gate barrier behind outgoing truck.",
    },
    "shadow_noise": {
        "label": "Tree shadow gust",
        "obj_class": "noise",
        "color": "dark",
        "subtype": "shadow",
        "zone_id": "warehouse_yard",
        "clock_time": "15:20",
        "motion_state": "moving",
        "confidence": 0.32,
        "dwell_repeat_frames": 1,
        "raw_caption": "Brief tree shadow sweeping across Warehouse Yard concrete.",
    },
}


@app.get("/")
async def root():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": "SentinelDock Drone Security Analyst Agent",
        "missions_loaded": len(store.bundles),
        "gemini_env_configured": resolve_api_key() is not None,
    }


@app.get("/api/property-map")
async def property_map():
    return serialize_property_map()


@app.get("/api/missions", response_model=list[MissionSummary])
async def list_missions():
    return store.list_summaries()


@app.get("/api/missions/{mission_id}", response_model=MissionBundle)
async def get_mission(mission_id: str, mode: str = "context_agent"):
    if mission_id not in store.specs:
        raise HTTPException(status_code=404, detail=f"Mission '{mission_id}' not found")
    if mode not in ("context_agent", "baseline_geofence", "baseline_keyword"):
        raise HTTPException(status_code=400, detail="Invalid mode")
    if mode == "context_agent":
        return store.bundles[mission_id]
    spec = store.specs[mission_id]
    bundle, _ = run_mission_pipeline(
        mission_id=spec.mission_id,
        name=spec.name,
        description=spec.description,
        date_label=spec.date_label,
        focus_tags=spec.focus_tags,
        raw_frames=store.raw_frames[mission_id],
        mode=mode,
        build_index=False,
    )
    return bundle


@app.post("/api/missions/{mission_id}/reset", response_model=MissionBundle)
async def reset_mission(mission_id: str):
    try:
        return store.reset_mission(mission_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Mission not found or cannot reset custom upload")


@app.post("/api/search", response_model=list[SearchResultItem])
async def search_frames(req: SearchQuery):
    if req.mission_id not in store.indices:
        raise HTTPException(status_code=404, detail=f"Mission '{req.mission_id}' not found")
    return store.indices[req.mission_id].search(req)


@app.post("/api/qa", response_model=QAResponse)
async def qa_endpoint(
    req: QARequest,
    x_gemini_api_key: Optional[str] = Header(default=None),
):
    if req.mission_id not in store.bundles:
        raise HTTPException(status_code=404, detail=f"Mission '{req.mission_id}' not found")
    bundle, idx = store.get(req.mission_id)
    api_key = resolve_api_key(x_gemini_api_key)
    return await answer_followup_question(bundle, idx, req.question, api_key=api_key)


@app.get("/api/presets")
async def get_injection_presets():
    return INJECTION_PRESETS


@app.post("/api/inject", response_model=MissionBundle)
async def inject_event(req: InjectEventRequest):
    if req.mission_id not in store.specs:
        raise HTTPException(status_code=404, detail="Mission not found")

    cfg = dict(INJECTION_PRESETS.get(req.preset or "", {}))
    zone_id = req.zone_id or cfg.get("zone_id") or "main_gate"
    if zone_id not in ZONES:
        zone_id = "main_gate"
    cx, cy = get_zone_center(zone_id)
    px = req.x if req.x is not None else cx
    py = req.y if req.y is not None else cy

    clock_time = req.clock_time or cfg.get("clock_time") or "00:30"
    existing = store.raw_frames[req.mission_id]
    last_epoch = existing[-1].telemetry.epoch_sec if existing else 0
    # Guarantee repeat-vehicle preset uses >10 min gap to trigger visit #2+
    gap = 1200 if req.preset == "repeat_f150" else 60
    start_epoch = last_epoch + gap

    obj_class_raw = req.obj_class.value if req.obj_class else cfg.get("obj_class")
    label = req.label if req.label is not None else cfg.get("label", "")
    color = req.color or cfg.get("color")
    subtype = req.subtype or cfg.get("subtype")
    motion_state = req.motion_state or cfg.get("motion_state") or "stationary"
    authorized = req.authorized or bool(cfg.get("authorized", False))
    confidence = req.confidence if req.preset is None else cfg.get("confidence", req.confidence)
    battery_pct = req.battery_pct if req.battery_pct is not None else cfg.get("battery_pct", 58.0)
    wind_mps = req.wind_mps if req.wind_mps is not None else cfg.get("wind_mps", 4.2)
    weather = req.weather or (WeatherCondition.NIGHT if int(clock_time.split(":")[0]) >= 20 or int(clock_time.split(":")[0]) < 6 else WeatherCondition.CLEAR)
    visibility = req.visibility if req.visibility is not None else (0.35 if weather == WeatherCondition.FOG else 0.92)
    gate_open = req.gate_open or bool(cfg.get("gate_open", False))
    thermal = req.thermal_signature or cfg.get("thermal_signature") or "none"
    repeats = req.dwell_repeat_frames if req.preset is None else cfg.get("dwell_repeat_frames", req.dwell_repeat_frames)
    step_sec = req.dwell_step_sec if req.preset is None else cfg.get("dwell_step_sec", req.dwell_step_sec)

    base_caption = req.raw_caption or cfg.get("raw_caption") or (
        f"Injected event: {label or 'telemetry anomaly'} observed at {ZONES[zone_id].name}, {clock_time}."
    )

    appearance_tag = cfg.get("appearance_tag") or (f"inj_{uuid.uuid4().hex[:6]}" if label else None)

    for i in range(repeats):
        next_idx = len(existing) + 1
        fid = f"INJ-{next_idx:03d}"
        cur_epoch = start_epoch + i * step_sec
        # Increment display minute smoothly if multi-frame loiter injection
        hh, mm = int(clock_time.split(":")[0]) % 24, int(clock_time.split(":")[1]) % 60
        total_min = hh * 60 + mm + (i * step_sec) // 60
        cur_clock = f"{(total_min // 60) % 24:02d}:{total_min % 60:02d}"
        dets: list[Detection] = []
        if obj_class_raw and label:
            dets.append(
                Detection(
                    det_id=f"DI-{next_idx}-1",
                    obj_class=ObjectClass(obj_class_raw),
                    label=label,
                    color=color,
                    make_model=cfg.get("make_model"),
                    subtype=subtype,
                    confidence=confidence,
                    x=min(96.0, max(4.0, px + (i % 2) * 1.5)),
                    y=min(96.0, max(4.0, py)),
                    w=8.0 if obj_class_raw in ("vehicle", "hazard") else 3.2,
                    h=5.0 if obj_class_raw in ("vehicle", "hazard") else 3.2,
                    motion_state=motion_state,
                    authorized=authorized,
                    plate_hint=cfg.get("plate_hint"),
                    thermal_signature=thermal,
                    appearance_tag=appearance_tag,
                )
            )
        sensor_mode = "thermal_fusion" if thermal in ("warm", "hot", "extreme") else ("low_light" if weather in (WeatherCondition.NIGHT, WeatherCondition.FOG) else "rgb")
        tel = Telemetry(
            timestamp=f"2026-12-24T{cur_clock}:00",
            epoch_sec=cur_epoch,
            clock_time=cur_clock,
            drone_id="DOCK-01-DRONE",
            pos_x=min(95.0, max(5.0, px)),
            pos_y=min(95.0, max(5.0, py + 5.0)),
            altitude_m=24.0,
            battery_pct=max(5.0, battery_pct - i * 1.0),
            wind_mps=wind_mps,
            visibility=visibility,
            weather=weather,
            sensor_mode=sensor_mode,  # type: ignore[arg-type]
            dock_status="airborne",
            gate_open=gate_open,
            zone_focus=zone_id,
        )
        existing.append(
            FrameInput(
                frame_id=fid,
                frame_index=next_idx,
                mission_id=req.mission_id,
                raw_caption=base_caption if i == 0 else f"{base_caption} (sustained frame #{i + 1})",
                telemetry=tel,
                detections=dets,
                perception_source="user_injected",
            )
        )

    return store._rebuild(req.mission_id)


@app.post("/api/upload-mission", response_model=MissionBundle)
async def upload_mission(
    req: UploadMissionRequest,
    x_gemini_api_key: Optional[str] = Header(default=None),
):
    if not req.frames:
        raise HTTPException(status_code=400, detail="At least one frame is required")
    zone_id = req.zone_id if req.zone_id in ZONES else "main_gate"
    cx, cy = get_zone_center(zone_id)
    api_key = resolve_api_key(x_gemini_api_key) if req.use_gemini else None

    mission_id = f"upload_{uuid.uuid4().hex[:8]}"
    frames: list[FrameInput] = []

    for i, item in enumerate(req.frames[:24], start=1):
        dets: list[Detection] = []
        caption = ""
        source = "client_heuristic"

        if api_key:
            vlm_res = await analyze_image_with_gemini(
                image_data_url=item.image_data_url,
                zone_name=ZONES[zone_id].name,
                clock_time=item.clock_time,
                api_key=api_key,
            )
            if vlm_res:
                source = "gemini_vlm"
                caption = str(vlm_res.get("caption", "")).strip()
                for j, obj in enumerate(vlm_res.get("objects", [])[:6], start=1):
                    oc = str(obj.get("obj_class", "noise")).lower()
                    if oc not in ("person", "vehicle", "animal", "hazard", "noise"):
                        oc = "noise"
                    ms = str(obj.get("motion_state", "stationary")).lower()
                    if ms not in ("stationary", "moving", "pacing", "entering", "exiting", "expanding", "passing"):
                        ms = "stationary"
                    dets.append(
                        Detection(
                            det_id=f"UP-{i}-{j}",
                            obj_class=ObjectClass(oc),
                            label=str(obj.get("label", oc.title())),
                            color=str(obj.get("color", "")) or None,
                            subtype=str(obj.get("subtype", "")) or None,
                            confidence=float(min(1.0, max(0.1, obj.get("confidence", 0.7)))),
                            x=min(92.0, max(8.0, cx + (j - 1) * 4.0 - 2.0)),
                            y=min(92.0, max(8.0, cy)),
                            motion_state=ms,  # type: ignore[arg-type]
                            authorized=False,
                        )
                    )

        if source == "client_heuristic":
            lighting = "very low light (night)" if item.brightness < 0.24 else ("dim/dusk light" if item.brightness < 0.45 else "daylight")
            colors_txt = ", ".join(item.dominant_colors[:3]) if item.dominant_colors else "neutral tones"
            motion_txt = "high motion" if item.motion_score >= 0.25 else ("moderate motion" if item.motion_score >= 0.1 else "static scene")
            note_txt = f" User note: {item.user_note}." if item.user_note else ""
            caption = (
                f"Uploaded frame '{item.filename}' ({lighting}, {motion_txt} score={item.motion_score:.2f}, "
                f"dominant palette: {colors_txt}).{note_txt} "
                "Add a Gemini API key in Settings for live VLM object detection."
            )
            if item.motion_score >= 0.22:
                dets.append(
                    Detection(
                        det_id=f"UPH-{i}-1",
                        obj_class=ObjectClass.NOISE,
                        label=f"Motion region (diff {item.motion_score:.2f})",
                        subtype="motion_diff",
                        confidence=min(0.45, 0.25 + item.motion_score * 0.4),
                        x=cx,
                        y=cy,
                        motion_state="moving",
                    )
                )

        is_dark = item.brightness < 0.28
        weather = WeatherCondition.NIGHT if is_dark else WeatherCondition.CLEAR
        tel = Telemetry(
            timestamp=f"2026-12-24T{item.clock_time}:00",
            epoch_sec=int(item.timestamp_sec or (i - 1) * 15),
            clock_time=item.clock_time,
            drone_id="UPLOAD-STREAM",
            pos_x=cx,
            pos_y=cy,
            altitude_m=26.0,
            battery_pct=max(20.0, 96.0 - i * 1.2),
            lux=round(item.brightness * 12000.0, 1),
            visibility=0.9 if not is_dark else 0.65,
            weather=weather,
            sensor_mode="low_light" if is_dark else "rgb",
            dock_status="airborne",
            zone_focus=zone_id,
        )
        frames.append(
            FrameInput(
                frame_id=f"U-{i:03d}",
                frame_index=i,
                mission_id=mission_id,
                raw_caption=caption,
                telemetry=tel,
                detections=dets,
                image_data_url=item.image_data_url,
                perception_source=source,  # type: ignore[arg-type]
            )
        )

    store.specs[mission_id] = MissionSpec(
        mission_id=mission_id,
        name=req.mission_name,
        description=f"Custom uploaded footage ({len(frames)} extracted keyframes) analyzed at {ZONES[zone_id].name}.",
        date_label="Uploaded",
        focus_tags=["custom-upload", frames[0].perception_source],
        frames=frames,
    )
    store.raw_frames[mission_id] = frames
    return store._rebuild(mission_id)


@app.get("/api/experiments")
async def get_experiments():
    """Return verified benchmark results generated by eval/benchmark.py."""
    if EVAL_RESULTS_PATH.exists():
        return json.loads(EVAL_RESULTS_PATH.read_text(encoding="utf-8"))
    # Compute live on demand if file not yet written
    from eval.benchmark import run_benchmark

    return run_benchmark(save=False)
