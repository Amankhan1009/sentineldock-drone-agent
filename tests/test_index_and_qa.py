"""Tests for SQLite FTS5 + TF-IDF hybrid frame index and grounded Q&A agent."""

from __future__ import annotations

import asyncio

from backend.missions import get_mission_specs
from backend.pipeline import run_mission_pipeline
from backend.qa_agent import answer_followup_question
from backend.schemas import SearchQuery


def _build_daily():
    spec = get_mission_specs()["daily_perimeter_24h"]
    bundle, idx = run_mission_pipeline(
        mission_id=spec.mission_id,
        name=spec.name,
        description=spec.description,
        date_label=spec.date_label,
        focus_tags=spec.focus_tags,
        raw_frames=spec.frames,
        mode="context_agent",
        build_index=True,
    )
    assert idx is not None
    return bundle, idx


def test_search_all_truck_events():
    bundle, idx = _build_daily()
    res = idx.search(SearchQuery(mission_id=bundle.mission_id, query="show all truck events"))
    ids = {r.frame_id for r in res}
    assert "F-004" in ids
    assert "F-010" in ids


def test_search_by_time_window_midnight_wrap():
    bundle, idx = _build_daily()
    res = idx.search(SearchQuery(mission_id=bundle.mission_id, start_time="23:50", end_time="00:10"))
    ids = {r.frame_id for r in res}
    assert "F-021" in ids
    assert "F-025" in ids
    assert "F-004" not in ids


def test_search_by_zone_and_severity():
    bundle, idx = _build_daily()
    res = idx.search(SearchQuery(mission_id=bundle.mission_id, zone_id="main_gate", severity="CRITICAL"))
    assert len(res) >= 1
    assert all(r.max_severity.value == "CRITICAL" for r in res)


def test_qa_what_objects_and_repeat_visit():
    bundle, idx = _build_daily()
    r1 = asyncio.run(answer_followup_question(bundle, idx, "What objects were in the video?"))
    assert "Ford F150" in r1.answer
    assert len(r1.cited_frames) >= 1

    r2 = asyncio.run(answer_followup_question(bundle, idx, "Which vehicle entered twice today?"))
    assert "Ford F150" in r2.answer
    assert "2 time" in r2.answer or "Visit #2" in r2.answer
    assert any(c["frame_id"] == "F-010" for c in r2.cited_frames)

    r3 = asyncio.run(answer_followup_question(bundle, idx, "Why were some events suppressed?"))
    assert "suppressed" in r3.answer.lower()
    assert len(r3.cited_frames) >= 1
