"""End-to-end 5-stage SentinelDock Drone Security Analyst pipeline."""

from __future__ import annotations

import time
from typing import Any

from backend.index import HybridFrameIndex
from backend.property_map import ZONES, get_zone_for_point
from backend.reid_memory import EntityMemoryStore
from backend.rules import SEVERITY_RANK, compute_threat_score, evaluate_frame_rules, max_severity_of
from backend.schemas import (
    Alert,
    EntityTrack,
    FrameInput,
    MissionBundle,
    ObjectClass,
    ProcessedFrame,
    Severity,
)


def _format_log_entry(frame: FrameInput, zone_name: str, det_records: list[tuple[Any, EntityTrack | None, dict[str, Any]]], active_alerts: list[Alert]) -> str:
    """Produce concise assignment-style log line grounded in frame detections & alerts."""
    clock = frame.telemetry.clock_time
    if not det_records:
        if any(a.rule_id == "TEL-LOW-BATTERY" for a in active_alerts):
            return f"Low battery ({frame.telemetry.battery_pct:.0f}%) alert at {zone_name}, {clock}."
        return f"All clear at {zone_name}, {clock} (drone {frame.telemetry.dock_status})."

    # Prefer highest-priority active alert narrative for clarity
    loiter = next((a for a in active_alerts if a.rule_id == "SEC-LOITERING"), None)
    if loiter:
        return f"Person loitering at {loiter.zone_name}, {clock}."
    tailgate = next((a for a in active_alerts if a.rule_id == "SEC-TAILGATE"), None)
    if tailgate:
        return f"Tailgating vehicle at {tailgate.zone_name}, {clock}."
    fire = next((a for a in active_alerts if a.rule_id == "SAF-FIRE"), None)
    if fire:
        return f"Fire hazard detected at {fire.zone_name}, {clock}."

    # Otherwise describe primary object cleanly
    det, track, trans = det_records[0]
    z = get_zone_for_point(det.x, det.y)
    suffix = ""
    if trans.get("is_new_visit") and trans.get("visit_count", 1) >= 2:
        suffix = f" (visit #{trans['visit_count']} today)"
    elif det.obj_class == ObjectClass.NOISE:
        suffix = " [filtered artifact]"
    elif z.zone_type == "exterior":
        suffix = " [outside geofence]"
    elif det.authorized and det.obj_class in (ObjectClass.PERSON, ObjectClass.VEHICLE):
        suffix = " [authorized]"
    return f"{det.label} spotted at {z.name}, {clock}{suffix}."


def _build_enriched_description(
    frame: FrameInput,
    zone_name: str,
    det_records: list[tuple[Any, EntityTrack | None, dict[str, Any]]],
    active_alerts: list[Alert],
    suppressed: list[Alert],
) -> str:
    tel = frame.telemetry
    parts = [frame.raw_caption.rstrip(".") + "."]
    parts.append(
        f"Drone at ({tel.pos_x:.0f}m, {tel.pos_y:.0f}m), alt {tel.altitude_m:.0f}m, "
        f"battery {tel.battery_pct:.0f}%, sensor={tel.sensor_mode}, weather={tel.weather.value} (vis {tel.visibility:.2f})."
    )
    if det_records:
        mem_notes = []
        for det, track, trans in det_records:
            if not track:
                continue
            note = f"{track.entity_id} ({det.label}, conf {det.confidence:.2f})"
            if trans.get("is_new_visit") and trans.get("visit_count", 1) >= 2:
                note += f" — repeat visit #{trans['visit_count']}, prior: {trans.get('prev_visit_summary')}"
            elif trans.get("dwell_sec", 0) >= 60:
                note += f" — dwell {trans['dwell_sec']}s"
            mem_notes.append(note)
        if mem_notes:
            parts.append("Tracked: " + "; ".join(mem_notes) + ".")
    if active_alerts:
        parts.append("Alerts: " + "; ".join(f"{a.severity.value} {a.title}" for a in active_alerts) + ".")
    elif suppressed:
        parts.append(f"Suppressed {len(suppressed)} benign/noise signal(s) in {zone_name}.")
    return " ".join(parts)


def generate_one_sentence_summary(
    name: str,
    frames: list[ProcessedFrame],
    entities: list[EntityTrack],
    alerts: list[Alert],
    suppressed: list[Alert],
) -> str:
    """Build a crisp, 100% evidence-grounded one-sentence mission summary."""
    if not frames:
        return f"{name} contains no indexed frames yet."
    t_start = frames[0].clock_time
    t_end = frames[-1].clock_time
    repeat_ents = [e for e in entities if e.is_repeat_visitor]
    hazards = [a for a in alerts if a.category == "safety"]
    loiter = [a for a in alerts if a.rule_id == "SEC-LOITERING"]
    tailgate = [a for a in alerts if a.rule_id == "SEC-TAILGATE"]
    battery = [a for a in alerts if a.rule_id == "TEL-LOW-BATTERY"]

    highlights: list[str] = []
    if repeat_ents:
        top = repeat_ents[0]
        zones = " and ".join(ZONES[z].name if z in ZONES else z for z in top.zones_visited[:2])
        highlights.append(f"a repeat {top.canonical_label} ({top.visit_count} visits across {zones})")
    if loiter:
        highlights.append(f"midnight/after-hours loitering at {loiter[0].zone_name} ({loiter[0].clock_time})")
    if tailgate:
        highlights.append(f"unauthorized tailgating at {tailgate[0].zone_name} ({tailgate[0].clock_time})")
    if hazards:
        highlights.append(f"a {hazards[-1].title.lower()} at {hazards[-1].zone_name}")
    if any(a.rule_id == "SEC-THERMAL-PERSON" for a in alerts):
        tp = next(a for a in alerts if a.rule_id == "SEC-THERMAL-PERSON")
        highlights.append(f"a thermal-confirmed concealed person at {tp.zone_name}")
    if battery:
        highlights.append(f"a low-battery RTD warning ({battery[0].clock_time})")
    if not highlights:
        if alerts:
            highlights.append(f"{len(alerts)} active alert(s) centered at {alerts[0].zone_name}")
        else:
            highlights.append("no active security or safety threats")

    if len(highlights) == 1:
        hl_text = highlights[0]
    elif len(highlights) == 2:
        hl_text = f"{highlights[0]} and {highlights[1]}"
    else:
        hl_text = ", ".join(highlights[:-1]) + f", and {highlights[-1]}"

    return (
        f"Across {len(frames)} frames ({t_start}–{t_end}), SentinelDock monitored {name} "
        f"and flagged {hl_text}, while suppressing {len(suppressed)} benign or low-confidence event(s)."
    )


def _generate_executive_digest(
    entities: list[EntityTrack],
    alerts: list[Alert],
    suppressed: list[Alert],
) -> tuple[str, list[str]]:
    crit_n = sum(1 for a in alerts if a.severity == Severity.CRITICAL)
    high_n = sum(1 for a in alerts if a.severity == Severity.HIGH)
    repeat_n = sum(1 for e in entities if e.is_repeat_visitor)
    digest = (
        f"{len(alerts)} actionable alert(s) raised ({crit_n} critical, {high_n} high), "
        f"{len(suppressed)} false-positive/benign signal(s) suppressed, "
        f"{len(entities)} unique entity track(s) maintained ({repeat_n} repeat visitor(s))."
    )
    recs: list[str] = []
    seen: set[str] = set()
    for a in sorted(alerts, key=lambda x: -SEVERITY_RANK[x.severity]):
        if a.recommendation not in seen:
            seen.add(a.recommendation)
            recs.append(f"[{a.severity.value} · {a.zone_name} {a.clock_time}] {a.recommendation}")
        if len(recs) >= 5:
            break
    if not recs:
        recs.append("Maintain autonomous scheduled patrol cadence; no operator intervention required.")
    return digest, recs


def run_mission_pipeline(
    mission_id: str,
    name: str,
    description: str,
    date_label: str,
    focus_tags: list[str],
    raw_frames: list[FrameInput],
    mode: str = "context_agent",
    build_index: bool = True,
) -> tuple[MissionBundle, HybridFrameIndex | None]:
    """Process a sequence of drone frames through the 5-stage SentinelDock pipeline."""
    t0_all = time.perf_counter()
    memory = EntityMemoryStore()
    processed_frames: list[ProcessedFrame] = []
    all_alerts: list[Alert] = []
    all_suppressed: list[Alert] = []
    alert_counter = [0]
    recent_context: dict[str, Any] = {}

    index = HybridFrameIndex(mission_id) if build_index else None

    for frame in raw_frames:
        timings: dict[str, float] = {}

        # Stage 1: Telemetry & geofence zone resolution
        t1 = time.perf_counter()
        zone_focus = frame.telemetry.zone_focus
        if zone_focus and zone_focus in ZONES:
            primary_zone = ZONES[zone_focus]
        else:
            primary_zone = get_zone_for_point(frame.telemetry.pos_x, frame.telemetry.pos_y)
        timings["telemetry_ms"] = round((time.perf_counter() - t1) * 1000.0, 3)

        # Stage 2 & 3: Cross-frame Entity Re-ID & Episodic Memory
        t2 = time.perf_counter()
        det_records = []
        frame_entity_ids: list[str] = []
        for det in frame.detections:
            dz = get_zone_for_point(det.x, det.y)
            track, trans = memory.update(
                det=det,
                frame_id=frame.frame_id,
                clock_time=frame.telemetry.clock_time,
                epoch_sec=frame.telemetry.epoch_sec,
                zone_id=dz.zone_id,
                zone_name=dz.name,
            )
            det_records.append((det, track, trans))
            if track and track.entity_id not in frame_entity_ids:
                frame_entity_ids.append(track.entity_id)
        timings["memory_ms"] = round((time.perf_counter() - t2) * 1000.0, 3)

        # Stage 4: Dual-Tier Rules, Suppression & Recommendations
        t3 = time.perf_counter()
        active_alerts, suppressed_alerts = evaluate_frame_rules(
            frame=frame,
            det_records=det_records,
            alert_counter=alert_counter,
            mode=mode,
            recent_context=recent_context,
        )
        max_sev = max_severity_of(active_alerts)
        threat = compute_threat_score(active_alerts, suppressed_alerts, frame.detections)
        log_entry = _format_log_entry(frame, primary_zone.name, det_records, active_alerts)
        enriched = _build_enriched_description(frame, primary_zone.name, det_records, active_alerts, suppressed_alerts)
        timings["rules_ms"] = round((time.perf_counter() - t3) * 1000.0, 3)

        tags = sorted(
            {
                primary_zone.zone_id,
                frame.telemetry.weather.value,
                frame.telemetry.sensor_mode,
                *(d.obj_class.value for d in frame.detections),
                *(a.rule_id.lower() for a in active_alerts),
            }
        )

        pf = ProcessedFrame(
            frame_id=frame.frame_id,
            frame_index=frame.frame_index,
            mission_id=mission_id,
            timestamp=frame.telemetry.timestamp,
            clock_time=frame.telemetry.clock_time,
            epoch_sec=frame.telemetry.epoch_sec,
            zone_id=primary_zone.zone_id,
            zone_name=primary_zone.name,
            telemetry=frame.telemetry,
            raw_caption=frame.raw_caption,
            enriched_description=enriched,
            log_entry=log_entry,
            detections=frame.detections,
            entity_ids=frame_entity_ids,
            alerts=active_alerts,
            suppressed_events=suppressed_alerts,
            max_severity=max_sev,
            threat_score=threat,
            perception_source=frame.perception_source,
            stage_timings_ms=timings,
            image_data_url=frame.image_data_url,
            tags=tags,
        )

        # Stage 5: Hybrid Frame-by-Frame Indexing
        if index is not None:
            t4 = time.perf_counter()
            index.add_frame(pf, commit=False)
            timings["index_ms"] = round((time.perf_counter() - t4) * 1000.0, 3)

        processed_frames.append(pf)
        all_alerts.extend(active_alerts)
        all_suppressed.extend(suppressed_alerts)

    if index is not None:
        index.conn.commit()

    entities = memory.all_tracks()
    summary = generate_one_sentence_summary(name, processed_frames, entities, all_alerts, all_suppressed)
    digest, recs = _generate_executive_digest(entities, all_alerts, all_suppressed)
    total_ms = round((time.perf_counter() - t0_all) * 1000.0, 2)
    avg_ms = round(total_ms / max(1, len(processed_frames)), 3)

    sev_counts = {s.value: sum(1 for a in all_alerts if a.severity == s) for s in Severity}
    stats = {
        "frame_count": len(processed_frames),
        "total_alerts": len(all_alerts),
        "critical_alerts": sev_counts["CRITICAL"],
        "high_alerts": sev_counts["HIGH"],
        "medium_alerts": sev_counts["MEDIUM"],
        "low_alerts": sev_counts["LOW"],
        "suppressed_count": len(all_suppressed),
        "suppression_rate_pct": round(100.0 * len(all_suppressed) / max(1, len(all_alerts) + len(all_suppressed)), 1),
        "tracked_entities": len(entities),
        "repeat_entities": sum(1 for e in entities if e.is_repeat_visitor),
        "severity_counts": sev_counts,
        "index": index.stats() if index else None,
        "zones_covered": sorted({f.zone_id for f in processed_frames}),
    }

    bundle = MissionBundle(
        mission_id=mission_id,
        name=name,
        description=description,
        date_label=date_label,
        focus_tags=focus_tags,
        frames=processed_frames,
        entities=entities,
        alerts=all_alerts,
        suppressed_alerts=all_suppressed,
        one_sentence_summary=summary,
        executive_digest=digest,
        recommendations=recs,
        pipeline_mode=mode,
        total_processing_ms=total_ms,
        avg_latency_ms=avg_ms,
        stats=stats,
    )
    return bundle, index
