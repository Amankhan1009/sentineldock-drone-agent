"""Pydantic schemas for telemetry, visual detections, memory, alerts, indexing, and Q&A."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class Severity(str, Enum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ObjectClass(str, Enum):
    PERSON = "person"
    VEHICLE = "vehicle"
    ANIMAL = "animal"
    HAZARD = "hazard"
    NOISE = "noise"


class WeatherCondition(str, Enum):
    CLEAR = "clear"
    PARTLY_CLOUDY = "partly_cloudy"
    DUSK = "dusk"
    NIGHT = "night"
    FOG = "fog"
    RAIN = "rain"


class ZoneDefinition(BaseModel):
    zone_id: str
    name: str
    zone_type: Literal["entry", "building", "perimeter", "hazard_sensitive", "public", "exterior", "dock"]
    x_min: float
    y_min: float
    x_max: float
    y_max: float
    restricted: bool = False
    restricted_hours: tuple[int, int] = (22, 6)  # start_hour inclusive, end_hour exclusive
    loiter_threshold_sec: int = 90
    description: str = ""
    color: str = "#38bdf8"


class Detection(BaseModel):
    det_id: str
    obj_class: ObjectClass
    label: str  # e.g. "Blue Ford F150", "Person (dark hoodie)"
    color: Optional[str] = None
    make_model: Optional[str] = None
    subtype: Optional[str] = None  # e.g. "truck", "van", "sedan", "suv", "smoke", "fire", "guard", "shadow"
    confidence: float = Field(ge=0.0, le=1.0)
    x: float = Field(ge=0.0, le=100.0)  # local property coordinates (meters, 0-100)
    y: float = Field(ge=0.0, le=100.0)
    w: float = Field(default=6.0, ge=1.0, le=40.0)
    h: float = Field(default=4.0, ge=1.0, le=40.0)
    heading_deg: float = 0.0
    motion_state: Literal["stationary", "moving", "pacing", "entering", "exiting", "expanding", "passing"] = "stationary"
    authorized: bool = False
    plate_hint: Optional[str] = None
    thermal_signature: Optional[Literal["none", "warm", "hot", "extreme"]] = "none"
    appearance_tag: Optional[str] = None  # optional visual re-id key/hint from VLM or simulation
    attributes: dict[str, Any] = Field(default_factory=dict)


class Telemetry(BaseModel):
    timestamp: str  # ISO-like or HH:MM:SS display string
    epoch_sec: int  # monotonic mission seconds for accurate dwell calculation
    clock_time: str  # "HH:MM" or "HH:MM:SS"
    drone_id: str = "DOCK-01-DRONE"
    lat: float = 18.5204
    lon: float = 73.8567
    pos_x: float = Field(default=50.0, ge=0.0, le=100.0)
    pos_y: float = Field(default=50.0, ge=0.0, le=100.0)
    altitude_m: float = Field(default=28.0, ge=0.0, le=120.0)
    heading_deg: float = 0.0
    gimbal_pitch_deg: float = -42.0
    speed_mps: float = 0.0
    battery_pct: float = Field(default=92.0, ge=0.0, le=100.0)
    wind_mps: float = 2.4
    gps_hdop: float = 0.8
    lux: float = 5000.0  # ambient light level
    visibility: float = Field(default=1.0, ge=0.0, le=1.0)
    weather: WeatherCondition = WeatherCondition.CLEAR
    sensor_mode: Literal["rgb", "low_light", "thermal_fusion"] = "rgb"
    dock_status: Literal["docked", "airborne", "returning", "charging"] = "airborne"
    gate_open: bool = False
    zone_focus: Optional[str] = None


class FrameInput(BaseModel):
    frame_id: str
    frame_index: int
    mission_id: str
    raw_caption: str
    telemetry: Telemetry
    detections: list[Detection] = Field(default_factory=list)
    image_data_url: Optional[str] = None  # optional base64 image for real uploads
    perception_source: Literal["simulated_structured", "client_heuristic", "gemini_vlm", "user_injected"] = "simulated_structured"
    notes: Optional[str] = None


class EntityTrack(BaseModel):
    entity_id: str  # e.g. VEH-001, PER-002
    obj_class: ObjectClass
    canonical_label: str
    color: Optional[str] = None
    subtype: Optional[str] = None
    authorized: bool = False
    first_seen_frame: str
    last_seen_frame: str
    first_seen_time: str
    last_seen_time: str
    first_seen_epoch: int
    last_seen_epoch: int
    total_frames: int = 1
    visit_count: int = 1
    zones_visited: list[str] = Field(default_factory=list)
    frame_ids: list[str] = Field(default_factory=list)
    visit_history: list[dict[str, Any]] = Field(default_factory=list)
    current_dwell_sec: int = 0
    max_dwell_sec: int = 0
    last_x: float = 0.0
    last_y: float = 0.0
    last_zone: str = "unknown"
    avg_confidence: float = 0.0
    is_repeat_visitor: bool = False
    risk_score: float = 0.0


class Alert(BaseModel):
    alert_id: str
    frame_id: str
    frame_index: int
    timestamp: str
    clock_time: str
    severity: Severity
    category: Literal["security", "safety", "contextual", "sensor", "telemetry"]
    rule_id: str
    title: str
    message: str
    zone_id: str
    zone_name: str
    entity_ids: list[str] = Field(default_factory=list)
    recommendation: str
    confidence: float = Field(ge=0.0, le=1.0)
    suppressed: bool = False
    suppression_reason: Optional[str] = None
    rule_trace: list[str] = Field(default_factory=list)
    evidence_frame_ids: list[str] = Field(default_factory=list)


class ProcessedFrame(BaseModel):
    frame_id: str
    frame_index: int
    mission_id: str
    timestamp: str
    clock_time: str
    epoch_sec: int
    zone_id: str
    zone_name: str
    telemetry: Telemetry
    raw_caption: str
    enriched_description: str
    log_entry: str  # e.g. "Blue Ford F150 spotted at garage, 12:00."
    detections: list[Detection]
    entity_ids: list[str]
    alerts: list[Alert]
    suppressed_events: list[Alert]
    max_severity: Severity
    threat_score: float = Field(ge=0.0, le=100.0)
    perception_source: str
    stage_timings_ms: dict[str, float] = Field(default_factory=dict)
    image_data_url: Optional[str] = None
    tags: list[str] = Field(default_factory=list)


class MissionSummary(BaseModel):
    mission_id: str
    name: str
    description: str
    frame_count: int
    date_label: str
    focus_tags: list[str]
    one_sentence_summary: str = ""
    total_alerts: int = 0
    critical_alerts: int = 0
    suppressed_count: int = 0
    tracked_entities: int = 0
    repeat_entities: int = 0


class MissionBundle(BaseModel):
    mission_id: str
    name: str
    description: str
    date_label: str
    focus_tags: list[str]
    frames: list[ProcessedFrame]
    entities: list[EntityTrack]
    alerts: list[Alert]
    suppressed_alerts: list[Alert]
    one_sentence_summary: str
    executive_digest: str
    recommendations: list[str]
    pipeline_mode: str
    total_processing_ms: float
    avg_latency_ms: float
    stats: dict[str, Any]


class SearchQuery(BaseModel):
    mission_id: str
    query: str = ""
    object_class: Optional[str] = None
    zone_id: Optional[str] = None
    severity: Optional[str] = None
    start_time: Optional[str] = None  # HH:MM
    end_time: Optional[str] = None    # HH:MM
    entity_id: Optional[str] = None
    limit: int = Field(default=30, ge=1, le=100)


class SearchResultItem(BaseModel):
    frame_id: str
    frame_index: int
    clock_time: str
    zone_name: str
    log_entry: str
    enriched_description: str
    max_severity: Severity
    threat_score: float
    entity_ids: list[str]
    object_labels: list[str]
    score: float
    match_reasons: list[str]


class QARequest(BaseModel):
    mission_id: str
    question: str


class QAResponse(BaseModel):
    question: str
    answer: str
    confidence: float
    mode: Literal["grounded_deterministic", "gemini_synthesized"]
    cited_frames: list[dict[str, Any]]
    related_entities: list[str]
    related_alerts: list[str]
    reasoning_steps: list[str]


class InjectEventRequest(BaseModel):
    mission_id: str
    preset: Optional[str] = None
    raw_caption: Optional[str] = None
    clock_time: Optional[str] = None
    zone_id: Optional[str] = None
    obj_class: Optional[ObjectClass] = None
    label: Optional[str] = None
    color: Optional[str] = None
    subtype: Optional[str] = None
    motion_state: Optional[Literal["stationary", "moving", "pacing", "entering", "exiting", "expanding", "passing"]] = None
    authorized: bool = False
    confidence: float = Field(default=0.9, ge=0.1, le=1.0)
    battery_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    wind_mps: Optional[float] = Field(default=None, ge=0.0, le=40.0)
    weather: Optional[WeatherCondition] = None
    visibility: Optional[float] = Field(default=None, ge=0.05, le=1.0)
    dwell_repeat_frames: int = Field(default=1, ge=1, le=6)
    dwell_step_sec: int = Field(default=45, ge=5, le=300)
    gate_open: bool = False
    thermal_signature: Optional[Literal["none", "warm", "hot", "extreme"]] = None
    x: Optional[float] = None
    y: Optional[float] = None


class UploadFrameItem(BaseModel):
    filename: str
    timestamp_sec: float = 0.0
    clock_time: str = "12:00"
    image_data_url: str
    brightness: float = 0.5  # 0-1 measured by client canvas
    motion_score: float = 0.0  # 0-1 frame-diff measured by client canvas
    dominant_colors: list[str] = Field(default_factory=list)
    edge_density: float = 0.0
    user_note: Optional[str] = None


class UploadMissionRequest(BaseModel):
    mission_name: str = "Uploaded Footage Analysis"
    zone_id: str = "main_gate"
    frames: list[UploadFrameItem]
    use_gemini: bool = False
