"""Unit and integration tests for telemetry geofencing, re-ID memory, and alert rules."""

from __future__ import annotations

from backend.missions import get_mission_specs
from backend.pipeline import run_mission_pipeline
from backend.property_map import get_zone_for_point, is_restricted_hour
from backend.schemas import Severity


def _run(mid: str, mode: str = "context_agent"):
    spec = get_mission_specs()[mid]
    bundle, idx = run_mission_pipeline(
        mission_id=spec.mission_id,
        name=spec.name,
        description=spec.description,
        date_label=spec.date_label,
        focus_tags=spec.focus_tags,
        raw_frames=spec.frames,
        mode=mode,
        build_index=True,
    )
    return bundle, idx


def test_geofence_zone_resolution():
    assert get_zone_for_point(50, 12).zone_id == "main_gate"
    assert get_zone_for_point(24, 36).zone_id == "garage"
    assert get_zone_for_point(75, 31).zone_id == "fuel_shed"
    assert get_zone_for_point(93, 50).zone_id == "east_road"
    assert get_zone_for_point(50, 50).zone_id == "drone_dock"


def test_restricted_hour_wraparound():
    gate = get_zone_for_point(50, 12)
    assert is_restricted_hour(gate, "00:01") is True
    assert is_restricted_hour(gate, "23:15") is True
    assert is_restricted_hour(gate, "12:00") is False


def test_blue_ford_f150_logged_and_repeat_detected():
    bundle, _ = _run("daily_perimeter_24h")
    f150_tracks = [e for e in bundle.entities if "Ford F150" in e.canonical_label]
    assert len(f150_tracks) == 1
    track = f150_tracks[0]
    assert track.visit_count == 2
    assert track.is_repeat_visitor is True
    assert "main_gate" in track.zones_visited
    assert "garage" in track.zones_visited

    repeat_alerts = [a for a in bundle.alerts if a.rule_id == "CTX-REPEAT-VEHICLE"]
    assert len(repeat_alerts) == 1
    assert "Blue Ford F150" in repeat_alerts[0].message
    assert "12:00" in repeat_alerts[0].message
    assert "visit #2" in repeat_alerts[0].message.lower()


def test_midnight_loitering_raised_with_recommendation():
    bundle, _ = _run("daily_perimeter_24h")
    loiter_alerts = [a for a in bundle.alerts if a.rule_id == "SEC-LOITERING"]
    assert len(loiter_alerts) >= 1
    first = loiter_alerts[0]
    assert first.severity == Severity.CRITICAL
    assert first.zone_id == "main_gate"
    assert "spotlight" in first.recommendation.lower() or "security" in first.recommendation.lower()


def test_benign_events_and_noise_suppressed():
    bundle, _ = _run("daily_perimeter_24h")
    sup_rules = {a.rule_id for a in bundle.suppressed_alerts}
    assert "SUP-GUARD-SHIFT" in sup_rules
    assert "SUP-NOISE" in sup_rules
    assert "SUP-EXTERIOR" in sup_rules
    assert "SUP-ANIMAL" in sup_rules
    assert "SUP-AUTH-DELIVERY" in sup_rules

    # Low battery alert MUST fire
    assert any(a.rule_id == "TEL-LOW-BATTERY" for a in bundle.alerts)


def test_emergency_drill_tailgate_breach_fire_wind():
    bundle, _ = _run("emergency_drill")
    rules = {a.rule_id for a in bundle.alerts}
    assert "SEC-TAILGATE" in rules
    assert "SEC-MULTI-ACTOR" in rules
    assert "SAF-HAZARD" in rules or "SAF-FIRE" in rules
    assert "SAF-FIRE" in rules
    assert "TEL-HIGH-WIND" in rules


def test_weather_stress_fog_suppression_and_thermal_escalation():
    bundle, _ = _run("weather_stress")
    sup_rules = {a.rule_id for a in bundle.suppressed_alerts}
    active_rules = {a.rule_id for a in bundle.alerts}
    assert "SUP-NOISE" in sup_rules
    assert "SUP-LOW-CONF" in sup_rules
    assert "SEC-PERIM-VEH" in active_rules
    assert "SEC-THERMAL-PERSON" in active_rules


def test_context_agent_reduces_false_positives_vs_baselines():
    kw_bundle, _ = _run("daily_perimeter_24h", mode="baseline_keyword")
    ctx_bundle, _ = _run("daily_perimeter_24h", mode="context_agent")
    assert len(ctx_bundle.alerts) < len(kw_bundle.alerts)
    assert "repeat" in ctx_bundle.one_sentence_summary.lower()
