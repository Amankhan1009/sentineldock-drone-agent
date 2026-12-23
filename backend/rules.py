"""Dual-tier security & safety alert engine with 3 ablation modes.

Modes:
  - baseline_keyword:   Single-frame naive keyword/object triggers (no telemetry, no memory).
  - baseline_geofence:  Adds geofence & restricted-hour rules (still no memory/suppression).
  - context_agent:      Full SentinelDock engine with cross-frame Re-ID, dwell-time loitering,
                        repeat-visitor alerts, authorized schedule suppression, confidence gating,
                        tailgating, hazard/fire escalation, and drone flight-safety alerts.
"""

from __future__ import annotations

from typing import Any

from backend.property_map import (
    AUTHORIZED_SCHEDULES,
    get_zone_for_point,
    is_night_hour,
    is_restricted_hour,
    parse_hour,
)
from backend.schemas import (
    Alert,
    Detection,
    EntityTrack,
    FrameInput,
    ObjectClass,
    Severity,
    WeatherCondition,
)

SEVERITY_RANK = {
    Severity.INFO: 0,
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}


def _make_alert(
    counter: list[int],
    frame: FrameInput,
    severity: Severity,
    category: str,
    rule_id: str,
    title: str,
    message: str,
    zone_id: str,
    zone_name: str,
    recommendation: str,
    confidence: float,
    entity_ids: list[str] | None = None,
    suppressed: bool = False,
    suppression_reason: str | None = None,
    rule_trace: list[str] | None = None,
    evidence_frame_ids: list[str] | None = None,
) -> Alert:
    counter[0] += 1
    return Alert(
        alert_id=f"ALT-{counter[0]:03d}",
        frame_id=frame.frame_id,
        frame_index=frame.frame_index,
        timestamp=frame.telemetry.timestamp,
        clock_time=frame.telemetry.clock_time,
        severity=severity,
        category=category,  # type: ignore[arg-type]
        rule_id=rule_id,
        title=title,
        message=message,
        zone_id=zone_id,
        zone_name=zone_name,
        entity_ids=entity_ids or [],
        recommendation=recommendation,
        confidence=round(min(1.0, max(0.0, confidence)), 2),
        suppressed=suppressed,
        suppression_reason=suppression_reason,
        rule_trace=rule_trace or [],
        evidence_frame_ids=evidence_frame_ids or [frame.frame_id],
    )


def _is_scheduled_guard(det: Detection, clock_time: str, zone_id: str) -> bool:
    if det.obj_class != ObjectClass.PERSON:
        return False
    sched = AUTHORIZED_SCHEDULES["security_guard_shift"]
    hour = parse_hour(clock_time)
    label_l = det.label.lower()
    sub_l = (det.subtype or "").lower()
    looks_like_guard = det.authorized or "guard" in label_l or "guard" in sub_l
    return looks_like_guard and sched["start_hour"] <= hour < sched["end_hour"] and zone_id in sched["allowed_zones"]


def _is_daytime_delivery(det: Detection, clock_time: str, zone_id: str) -> bool:
    if det.obj_class != ObjectClass.VEHICLE:
        return False
    sched = AUTHORIZED_SCHEDULES["daytime_deliveries"]
    hour = parse_hour(clock_time)
    return det.authorized and sched["start_hour"] <= hour < sched["end_hour"] and zone_id in sched["allowed_zones"]


def evaluate_frame_rules(
    frame: FrameInput,
    det_records: list[tuple[Detection, EntityTrack | None, dict[str, Any]]],
    alert_counter: list[int],
    mode: str = "context_agent",
    recent_context: dict[str, Any] | None = None,
) -> tuple[list[Alert], list[Alert]]:
    """Evaluate alerts and suppressed events for a single frame."""
    tel = frame.telemetry
    active: list[Alert] = []
    suppressed: list[Alert] = []
    ctx = recent_context or {}

    if mode == "baseline_keyword":
        # Naive Baseline A: triggers alert whenever a person, vehicle, hazard, or noisy text keyword appears.
        for det, track, _ in det_records:
            z = get_zone_for_point(det.x, det.y)
            eid = [track.entity_id] if track else []
            if det.obj_class == ObjectClass.PERSON:
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.HIGH,
                        "security",
                        "KW-PERSON",
                        "Person detected",
                        f"{det.label} seen at {z.name}, {tel.clock_time}.",
                        z.zone_id,
                        z.name,
                        "Manually inspect feed.",
                        det.confidence,
                        eid,
                        rule_trace=["keyword:person_present"],
                    )
                )
            elif det.obj_class == ObjectClass.VEHICLE:
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.MEDIUM,
                        "security",
                        "KW-VEHICLE",
                        "Vehicle detected",
                        f"{det.label} seen at {z.name}, {tel.clock_time}.",
                        z.zone_id,
                        z.name,
                        "Check vehicle plate manually.",
                        det.confidence,
                        eid,
                        rule_trace=["keyword:vehicle_present"],
                    )
                )
            elif det.obj_class == ObjectClass.HAZARD:
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.CRITICAL,
                        "safety",
                        "KW-HAZARD",
                        "Hazard detected",
                        f"{det.label} seen at {z.name}, {tel.clock_time}.",
                        z.zone_id,
                        z.name,
                        "Check zone immediately.",
                        det.confidence,
                        eid,
                        rule_trace=["keyword:hazard_present"],
                    )
                )
            elif det.obj_class == ObjectClass.NOISE and det.confidence >= 0.25:
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.MEDIUM,
                        "security",
                        "KW-MOTION",
                        "Motion anomaly",
                        f"Unclassified motion ({det.label}) at {z.name}, {tel.clock_time}.",
                        z.zone_id,
                        z.name,
                        "Inspect camera.",
                        det.confidence,
                        rule_trace=["keyword:motion_blob"],
                    )
                )
        return active, suppressed

    if mode == "baseline_geofence":
        # Baseline B: adds geofence + restricted-hour rules, still no memory/dwell/repeat/suppression.
        for det, track, _ in det_records:
            z = get_zone_for_point(det.x, det.y)
            eid = [track.entity_id] if track else []
            if z.zone_type == "exterior":
                continue
            if det.obj_class == ObjectClass.HAZARD:
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.CRITICAL,
                        "safety",
                        "GEO-HAZARD",
                        "Hazard in property zone",
                        f"{det.label} at {z.name}, {tel.clock_time}.",
                        z.zone_id,
                        z.name,
                        "Dispatch safety inspection.",
                        det.confidence,
                        eid,
                        rule_trace=[f"zone:{z.zone_id}", "class:hazard"],
                    )
                )
            elif det.obj_class == ObjectClass.PERSON and (is_restricted_hour(z, tel.clock_time) or is_night_hour(tel.clock_time)):
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.HIGH,
                        "security",
                        "GEO-NIGHT-PERSON",
                        "Person in restricted zone at night",
                        f"{det.label} at {z.name}, {tel.clock_time}.",
                        z.zone_id,
                        z.name,
                        "Verify authorization.",
                        det.confidence,
                        eid,
                        rule_trace=[f"zone:{z.zone_id}", "restricted_hour=true"],
                    )
                )
            elif det.obj_class == ObjectClass.PERSON and det.confidence >= 0.4:
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.MEDIUM,
                        "security",
                        "GEO-DAY-PERSON",
                        "Person inside perimeter",
                        f"{det.label} at {z.name}, {tel.clock_time}.",
                        z.zone_id,
                        z.name,
                        "Check guard log.",
                        det.confidence,
                        eid,
                        rule_trace=[f"zone:{z.zone_id}", "daytime_person"],
                    )
                )
            elif det.obj_class == ObjectClass.VEHICLE and is_restricted_hour(z, tel.clock_time):
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.HIGH,
                        "security",
                        "GEO-NIGHT-VEH",
                        "Vehicle in restricted hours",
                        f"{det.label} at {z.name}, {tel.clock_time}.",
                        z.zone_id,
                        z.name,
                        "Verify entry pass.",
                        det.confidence,
                        eid,
                        rule_trace=[f"zone:{z.zone_id}", "restricted_hour=true"],
                    )
                )
        return active, suppressed

    # === MODE: context_agent (Full SentinelDock Dual-Tier Engine) ===
    poor_visibility = tel.weather in (WeatherCondition.FOG, WeatherCondition.RAIN) or tel.visibility < 0.45
    primary_zone = get_zone_for_point(tel.pos_x, tel.pos_y)
    frame_persons_unauthorized: list[tuple[Detection, EntityTrack | None, str]] = []
    frame_auth_vehicle_entered = False
    frame_unauth_vehicle_at_gate: list[tuple[Detection, EntityTrack | None]] = []

    for det, track, trans in det_records:
        z = get_zone_for_point(det.x, det.y)
        eid = [track.entity_id] if track else []
        ev_frames = track.frame_ids[-5:] if track else [frame.frame_id]
        trace = [f"zone={z.zone_id}", f"clock={tel.clock_time}", f"conf={det.confidence:.2f}"]

        # 0. Exterior public road filtering (prevents passing-car noise)
        if z.zone_type == "exterior":
            suppressed.append(
                _make_alert(
                    alert_counter,
                    frame,
                    Severity.INFO,
                    "security",
                    "SUP-EXTERIOR",
                    "Exterior traffic ignored",
                    f"{det.label} passing outside perimeter on {z.name}, {tel.clock_time}.",
                    z.zone_id,
                    z.name,
                    "No action required — outside geofence.",
                    det.confidence,
                    eid,
                    suppressed=True,
                    suppression_reason="Outside property geofence (exterior public road)",
                    rule_trace=trace + ["geofence=exterior -> suppress"],
                )
            )
            continue

        # 1. Noise / shadow / glare suppression with weather-aware confidence gate
        if det.obj_class == ObjectClass.NOISE:
            reason = (
                "Transient low-confidence optical artifact under degraded visibility"
                if poor_visibility
                else "Non-threat environmental artifact (shadow/bird/glare)"
            )
            suppressed.append(
                _make_alert(
                    alert_counter,
                    frame,
                    Severity.INFO,
                    "sensor",
                    "SUP-NOISE",
                    "Environmental artifact suppressed",
                    f"Filtered {det.label} at {z.name}, {tel.clock_time} (conf {det.confidence:.2f}).",
                    z.zone_id,
                    z.name,
                    "No dispatch needed; logged for sensor-health audit.",
                    det.confidence,
                    eid,
                    suppressed=True,
                    suppression_reason=reason,
                    rule_trace=trace + [f"visibility={tel.visibility:.2f}", "class=noise -> suppress"],
                )
            )
            continue

        # 2. Confidence gating for ambiguous detections (non-hazard, non-thermal)
        is_thermal_confirmed = det.thermal_signature in ("warm", "hot", "extreme")
        if det.confidence < 0.48 and det.obj_class != ObjectClass.HAZARD and not is_thermal_confirmed:
            suppressed.append(
                _make_alert(
                    alert_counter,
                    frame,
                    Severity.LOW,
                    "sensor",
                    "SUP-LOW-CONF",
                    "Low-confidence detection held for review",
                    f"Uncertain {det.label} at {z.name}, {tel.clock_time} (conf {det.confidence:.2f}) — awaiting temporal confirmation.",
                    z.zone_id,
                    z.name,
                    "Monitor next frames for confirmation; avoid dispatching on single ambiguous frame.",
                    det.confidence,
                    eid,
                    suppressed=True,
                    suppression_reason=f"Confidence {det.confidence:.2f} below 0.48 threshold without thermal confirmation",
                    rule_trace=trace + ["conf<0.48", "thermal=none -> hold"],
                )
            )
            continue

        # 3. Animals logged informatively, not raised as human intruders
        if det.obj_class == ObjectClass.ANIMAL:
            suppressed.append(
                _make_alert(
                    alert_counter,
                    frame,
                    Severity.INFO,
                    "security",
                    "SUP-ANIMAL",
                    "Animal activity filtered",
                    f"{det.label} noted near {z.name}, {tel.clock_time}.",
                    z.zone_id,
                    z.name,
                    "No security response needed; animal class excluded from intrusion alerts.",
                    det.confidence,
                    eid,
                    suppressed=True,
                    suppression_reason="Non-human wildlife/pet class",
                    rule_trace=trace + ["class=animal -> suppress"],
                )
            )
            continue

        # 4. Safety hazards (smoke, fire, spill, obstruction) — ALWAYS zero suppression
        if det.obj_class == ObjectClass.HAZARD:
            sub = (det.subtype or det.label).lower()
            is_fire = "fire" in sub or "flame" in sub or det.thermal_signature == "extreme"
            in_sensitive = z.zone_type == "hazard_sensitive"
            sev = Severity.CRITICAL if (is_fire or in_sensitive) else Severity.HIGH
            title = "Fire / flame hazard detected" if is_fire else f"Safety hazard: {det.label}"
            rec = (
                "IMMEDIATE: Trigger site evacuation alarm, cut fuel-shed valve remotely if equipped, and dispatch fire response."
                if is_fire
                else "Hold drone at safe standoff altitude, zoom thermal/RGB feed, trigger warning beacon, and dispatch facilities safety lead."
            )
            active.append(
                _make_alert(
                    alert_counter,
                    frame,
                    sev,
                    "safety",
                    "SAF-FIRE" if is_fire else "SAF-HAZARD",
                    title,
                    f"{det.label} detected at {z.name}, {tel.clock_time}"
                    + (" — high-risk fuel storage zone!" if in_sensitive else "."),
                    z.zone_id,
                    z.name,
                    rec,
                    det.confidence,
                    eid,
                    rule_trace=trace + [f"hazard_sensitive={in_sensitive}", f"thermal={det.thermal_signature}"],
                    evidence_frame_ids=ev_frames,
                )
            )
            continue

        # 5. Vehicles
        if det.obj_class == ObjectClass.VEHICLE:
            if z.zone_id == "main_gate" and det.motion_state == "entering":
                if det.authorized:
                    frame_auth_vehicle_entered = True
                else:
                    frame_unauth_vehicle_at_gate.append((det, track))

            # 5a. Repeat visitor contextual rule (e.g., "Blue Ford F150 spotted twice today")
            if track and trans.get("is_new_visit") and trans.get("visit_count", 1) >= 2:
                prev_sum = trans.get("prev_visit_summary") or "earlier today"
                sev = Severity.HIGH if is_restricted_hour(z, tel.clock_time) or not det.authorized else Severity.MEDIUM
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        sev,
                        "contextual",
                        "CTX-REPEAT-VEHICLE",
                        f"Repeat vehicle sighting (Visit #{trans['visit_count']})",
                        f"{det.label} spotted at {z.name}, {tel.clock_time} — visit #{trans['visit_count']} today (previously at {prev_sum}).",
                        z.zone_id,
                        z.name,
                        "Cross-check delivery/visitor manifest for unscheduled return visit and capture license-plate close-up.",
                        det.confidence,
                        eid,
                        rule_trace=trace + [f"reid_match={track.entity_id}", f"visit_count={trans['visit_count']}", f"prev={prev_sum}"],
                        evidence_frame_ids=ev_frames,
                    )
                )
                continue

            # 5b. Authorized daytime delivery suppression
            if _is_daytime_delivery(det, tel.clock_time, z.zone_id):
                suppressed.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.INFO,
                        "contextual",
                        "SUP-AUTH-DELIVERY",
                        "Authorized daytime vehicle",
                        f"{det.label} logged at {z.name}, {tel.clock_time} within scheduled delivery window (07:00–18:00).",
                        z.zone_id,
                        z.name,
                        "Logged for daily manifest audit; no alert raised.",
                        det.confidence,
                        eid,
                        suppressed=True,
                        suppression_reason="Authorized vehicle within daytime delivery schedule",
                        rule_trace=trace + ["authorized=true", "daytime_schedule=match -> suppress"],
                    )
                )
                continue

            # 5c. Temporal confirmation in fog/low-light or suspicious perimeter creep
            dwell = trans.get("dwell_sec", 0)
            if z.zone_type == "perimeter" and not det.authorized and (
                (track and track.total_frames >= 2) or is_night_hour(tel.clock_time)
            ):
                sev = Severity.HIGH if is_restricted_hour(z, tel.clock_time) or is_night_hour(tel.clock_time) else Severity.MEDIUM
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        sev,
                        "security",
                        "SEC-PERIM-VEH",
                        "Suspicious vehicle along perimeter",
                        f"{det.label} tracked near {z.name}, {tel.clock_time} ({track.total_frames if track else 1} frames, dwell {dwell}s).",
                        z.zone_id,
                        z.name,
                        "Lock drone gimbal tracking on vehicle, activate perimeter floodlights, and alert gate security.",
                        min(0.98, det.confidence + (0.08 if track and track.total_frames >= 2 else 0.0)),
                        eid,
                        rule_trace=trace + ["zone_type=perimeter", f"consecutive_frames={track.total_frames if track else 1}", f"weather={tel.weather.value}"],
                        evidence_frame_ids=ev_frames,
                    )
                )
            elif is_restricted_hour(z, tel.clock_time) and not det.authorized:
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.HIGH,
                        "security",
                        "SEC-NIGHT-VEH",
                        "Unauthorized vehicle after hours",
                        f"{det.label} entered {z.name} at {tel.clock_time} during restricted hours.",
                        z.zone_id,
                        z.name,
                        "Verify gate access log, keep barrier closed, and dispatch patrol verification.",
                        det.confidence,
                        eid,
                        rule_trace=trace + ["authorized=false", "restricted_hour=true"],
                        evidence_frame_ids=ev_frames,
                    )
                )
            elif not det.authorized and dwell >= z.loiter_threshold_sec:
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.MEDIUM,
                        "contextual",
                        "SEC-VEH-DWELL",
                        "Unregistered vehicle prolonged dwell",
                        f"{det.label} stationary at {z.name}, {tel.clock_time} for {dwell}s (threshold {z.loiter_threshold_sec}s).",
                        z.zone_id,
                        z.name,
                        "Confirm driver authorization via gate intercom.",
                        det.confidence,
                        eid,
                        rule_trace=trace + [f"dwell={dwell}s >= {z.loiter_threshold_sec}s"],
                        evidence_frame_ids=ev_frames,
                    )
                )
            continue

        # 6. Persons
        if det.obj_class == ObjectClass.PERSON:
            # 6a. Scheduled authorized guard patrol suppression
            if _is_scheduled_guard(det, tel.clock_time, z.zone_id):
                suppressed.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.INFO,
                        "security",
                        "SUP-GUARD-SHIFT",
                        "Authorized guard patrol",
                        f"{det.label} patrolling {z.name} at {tel.clock_time} during scheduled shift (06:00–22:00).",
                        z.zone_id,
                        z.name,
                        "No action needed; shift patrol recorded in audit log.",
                        det.confidence,
                        eid,
                        suppressed=True,
                        suppression_reason="Authorized security personnel within scheduled shift window",
                        rule_trace=trace + ["authorized_guard=true", "shift_window=match -> suppress"],
                    )
                )
                continue

            if not det.authorized:
                frame_persons_unauthorized.append((det, track, z.zone_id))

            dwell = trans.get("dwell_sec", 0)
            restricted_now = is_restricted_hour(z, tel.clock_time)
            is_pacing = det.motion_state == "pacing"
            consec = track.total_frames if track else 1

            # 6b. Thermal-confirmed hidden person behind structure
            if is_thermal_confirmed and tel.sensor_mode == "thermal_fusion":
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.CRITICAL,
                        "security",
                        "SEC-THERMAL-PERSON",
                        "Thermal-confirmed concealed person",
                        f"{det.label} confirmed via thermal signature at {z.name}, {tel.clock_time} despite low-light/fog ({tel.visibility:.2f} visibility).",
                        z.zone_id,
                        z.name,
                        "Maintain thermal lock, notify on-call security immediately, and illuminate sector with drone spotlight.",
                        max(det.confidence, 0.88),
                        eid,
                        rule_trace=trace + ["sensor=thermal_fusion", f"thermal={det.thermal_signature}"],
                        evidence_frame_ids=ev_frames,
                    )
                )
                continue

            # 6c. Loitering state-machine escalation (dwell >= threshold OR pacing across >=2 frames at night)
            if not det.authorized and (dwell >= z.loiter_threshold_sec or (is_pacing and consec >= 2 and restricted_now)):
                sev = Severity.CRITICAL if restricted_now else Severity.HIGH
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        sev,
                        "security",
                        "SEC-LOITERING",
                        f"Person loitering at {z.name}",
                        f"{det.label} loitering at {z.name}, {tel.clock_time} (dwell {dwell}s, seen in {consec} frames).",
                        z.zone_id,
                        z.name,
                        "Activate drone spotlight and audible deterrence warning, verify gate/door lock remotely, and alert on-call security.",
                        det.confidence,
                        eid,
                        rule_trace=trace + [f"dwell={dwell}s", f"threshold={z.loiter_threshold_sec}s", f"pacing={is_pacing}", f"restricted={restricted_now}"],
                        evidence_frame_ids=ev_frames,
                    )
                )
                continue

            # 6d. Perimeter fence breach (west_fence / north_fence / fuel_shed / dock)
            if not det.authorized and z.zone_type in ("perimeter", "hazard_sensitive", "dock") and (restricted_now or det.motion_state == "entering"):
                sev = Severity.CRITICAL if z.zone_type in ("hazard_sensitive", "dock") or restricted_now else Severity.HIGH
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        sev,
                        "security",
                        "SEC-PERIM-BREACH",
                        f"Perimeter intrusion at {z.name}",
                        f"Unauthorized {det.label} inside restricted buffer {z.name} at {tel.clock_time}.",
                        z.zone_id,
                        z.name,
                        "Lock down adjacent building access, initiate continuous drone orbit tracking, and dispatch security team.",
                        det.confidence,
                        eid,
                        rule_trace=trace + [f"zone_type={z.zone_type}", f"restricted={restricted_now}"],
                        evidence_frame_ids=ev_frames,
                    )
                )
                continue

            # 6e. After-hours unauthorized person presence (early warning before loitering threshold)
            if not det.authorized and restricted_now:
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.HIGH,
                        "security",
                        "SEC-NIGHT-PERSON",
                        f"Unauthorized person after hours at {z.name}",
                        f"{det.label} detected at {z.name}, {tel.clock_time} during restricted hours ({z.restricted_hours[0]:02d}:00–{z.restricted_hours[1]:02d}:00).",
                        z.zone_id,
                        z.name,
                        "Track entity movement; escalate to loitering response if dwell exceeds threshold.",
                        det.confidence,
                        eid,
                        rule_trace=trace + ["authorized=false", "restricted_hour=true"],
                        evidence_frame_ids=ev_frames,
                    )
                )
            elif det.authorized and restricted_now and not _is_scheduled_guard(det, tel.clock_time, z.zone_id):
                active.append(
                    _make_alert(
                        alert_counter,
                        frame,
                        Severity.LOW,
                        "contextual",
                        "CTX-OFF-SHIFT-AUTH",
                        f"Authorized person outside shift window at {z.name}",
                        f"{det.label} detected at {z.name}, {tel.clock_time} after scheduled guard shift (06:00–22:00).",
                        z.zone_id,
                        z.name,
                        "Confirm shift handover or overtime authorization in live roster.",
                        det.confidence,
                        eid,
                        rule_trace=trace + ["authorized=true", "shift_window=miss", "restricted_hour=true"],
                        evidence_frame_ids=ev_frames,
                    )
                )

    # 7. Cross-entity relational rule: Tailgating at Main Gate
    prev_auth_entry_epoch = ctx.get("last_auth_gate_entry_epoch")
    if frame_auth_vehicle_entered:
        ctx["last_auth_gate_entry_epoch"] = tel.epoch_sec
    if frame_unauth_vehicle_at_gate and (
        frame_auth_vehicle_entered
        or tel.gate_open
        or (prev_auth_entry_epoch is not None and 0 <= tel.epoch_sec - prev_auth_entry_epoch <= 30)
    ):
        for det, track in frame_unauth_vehicle_at_gate:
            z = get_zone_for_point(det.x, det.y)
            active.append(
                _make_alert(
                    alert_counter,
                    frame,
                    Severity.CRITICAL,
                    "security",
                    "SEC-TAILGATE",
                    "Tailgating / unauthorized gate entry",
                    f"Unregistered {det.label} followed authorized entry through open {z.name} barrier at {tel.clock_time}.",
                    z.zone_id,
                    z.name,
                    "Force-close main gate barrier, log plate capture, track vehicle across driveway, and dispatch immediate intercept.",
                    det.confidence,
                    [track.entity_id] if track else [],
                    rule_trace=["gate_open_or_recent_auth=true", "unregistered_vehicle_entering=true"],
                )
            )

    # 8. Cross-entity relational rule: Multi-actor coordinated breach (>=2 unauthorized people in same zone)
    zone_counts: dict[str, list[EntityTrack]] = {}
    for _, track, zid in frame_persons_unauthorized:
        if track:
            zone_counts.setdefault(zid, []).append(track)
    for zid, tracks in zone_counts.items():
        if len(tracks) >= 2:
            z = get_zone_for_point(tracks[0].last_x, tracks[0].last_y)
            active.append(
                _make_alert(
                    alert_counter,
                    frame,
                    Severity.CRITICAL,
                    "security",
                    "SEC-MULTI-ACTOR",
                    f"Multiple unauthorized actors at {z.name}",
                    f"{len(tracks)} unauthorized individuals detected simultaneously in {z.name} at {tel.clock_time}.",
                    z.zone_id,
                    z.name,
                    "Escalate to priority dispatch — potential coordinated intrusion; widen drone FOV to track both vectors.",
                    0.93,
                    [t.entity_id for t in tracks],
                    rule_trace=[f"unauth_person_count={len(tracks)}", f"zone={zid}"],
                )
            )

    # 9. Drone telemetry & flight-safety rules
    if tel.battery_pct <= 20.0 and tel.dock_status != "docked":
        sev = Severity.CRITICAL if tel.battery_pct <= 12.0 else Severity.HIGH
        active.append(
            _make_alert(
                alert_counter,
                frame,
                sev,
                "telemetry",
                "TEL-LOW-BATTERY",
                "Drone low battery — Return-to-Dock required",
                f"{tel.drone_id} battery at {tel.battery_pct:.0f}% while airborne ({tel.clock_time}).",
                primary_zone.zone_id,
                primary_zone.name,
                "Initiate autonomous Return-to-Dock (RTD) now and hand off active zone watch to fixed perimeter cameras.",
                1.0,
                rule_trace=[f"battery_pct={tel.battery_pct:.1f}% <= 20%", f"dock_status={tel.dock_status}"],
            )
        )

    if tel.wind_mps >= 12.0 and tel.dock_status == "airborne":
        sev = Severity.HIGH if tel.wind_mps >= 16.0 else Severity.MEDIUM
        active.append(
            _make_alert(
                alert_counter,
                frame,
                sev,
                "telemetry",
                "TEL-HIGH-WIND",
                "High wind gust advisory",
                f"Wind speed reached {tel.wind_mps:.1f} m/s (GPS HDOP {tel.gps_hdop:.1f}) at {tel.clock_time}.",
                primary_zone.zone_id,
                primary_zone.name,
                "Lower cruise altitude slightly for wind stability, tighten gimbal stabilization, and stage early RTD if gusts exceed 16 m/s.",
                0.98,
                rule_trace=[f"wind_mps={tel.wind_mps:.1f} >= 12.0", f"gps_hdop={tel.gps_hdop:.1f}"],
            )
        )

    return active, suppressed


def max_severity_of(alerts: list[Alert]) -> Severity:
    if not alerts:
        return Severity.INFO
    return max((a.severity for a in alerts), key=lambda s: SEVERITY_RANK[s])


def compute_threat_score(alerts: list[Alert], suppressed: list[Alert], detections: list[Detection]) -> float:
    """Compute a bounded 0-100 frame threat score for timeline visualization."""
    if not alerts:
        return 6.0 if suppressed else (4.0 if detections else 0.0)
    weights = {
        Severity.INFO: 4.0,
        Severity.LOW: 16.0,
        Severity.MEDIUM: 38.0,
        Severity.HIGH: 68.0,
        Severity.CRITICAL: 94.0,
    }
    base = max(weights[a.severity] for a in alerts)
    bonus = min(6.0, (len(alerts) - 1) * 3.0)
    return round(min(100.0, base + bonus), 1)
