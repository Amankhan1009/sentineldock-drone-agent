"""Grounded Follow-Up Q&A Agent with frame citations and optional Gemini synthesis."""

from __future__ import annotations

import re
from typing import Optional

from backend.index import HybridFrameIndex
from backend.property_map import ZONES
from backend.schemas import MissionBundle, QAResponse, SearchQuery, Severity
from backend.vlm_client import synthesize_qa_with_gemini


def _cite_dict(bundle: MissionBundle, frame_id: str) -> dict:
    f = next((x for x in bundle.frames if x.frame_id == frame_id), None)
    if not f:
        return {"frame_id": frame_id, "clock_time": "", "zone_name": "", "log_entry": ""}
    return {
        "frame_id": f.frame_id,
        "frame_index": f.frame_index,
        "clock_time": f.clock_time,
        "zone_name": f.zone_name,
        "log_entry": f.log_entry,
        "max_severity": f.max_severity.value,
    }


def _extract_time_window(q: str) -> tuple[Optional[str], Optional[str]]:
    lower = q.lower()
    if "midnight" in lower:
        return ("23:45", "00:30")
    if "morning" in lower:
        return ("06:00", "11:59")
    if "afternoon" in lower or "midday" in lower or "noon" in lower:
        return ("12:00", "17:59")
    if "evening" in lower or "dusk" in lower:
        return ("18:00", "21:59")
    if "night" in lower:
        return ("20:00", "05:59")
    times = re.findall(r"\b(\d{1,2}:\d{2})\b", q)
    if len(times) >= 2:
        return (times[0], times[1])
    return (None, None)


async def answer_followup_question(
    bundle: MissionBundle,
    index: HybridFrameIndex,
    question: str,
    api_key: Optional[str] = None,
) -> QAResponse:
    """Answer follow-up questions strictly grounded in indexed frames, memory & alerts."""
    q = question.strip()
    ql = q.lower()
    steps: list[str] = [f"Parsed user query: '{q}'"]

    cited_ids: list[str] = []
    related_entities: list[str] = []
    related_alerts: list[str] = []
    answer_parts: list[str] = []

    # Intent 1: Mission summary
    if any(k in ql for k in ("summarize", "summary", "overview", "recap", "what happened")):
        steps.append("Matched intent: mission_summary -> using cross-frame executive digest")
        answer_parts.append(bundle.one_sentence_summary)
        for a in bundle.alerts[:4]:
            if a.frame_id not in cited_ids:
                cited_ids.append(a.frame_id)
            related_alerts.append(a.alert_id)

    # Intent 2: Repeat / twice / multiple visits
    elif any(k in ql for k in ("twice", "repeat", "again", "how many times", "return", "revisit")):
        steps.append("Matched intent: repeat_visitor_memory -> querying EntityMemoryStore")
        repeats = [e for e in bundle.entities if e.is_repeat_visitor]
        # Filter by entity mention if specific color/label appears
        specific = [
            e for e in bundle.entities
            if any(tok in e.canonical_label.lower() for tok in re.findall(r"[a-z0-9]+", ql) if len(tok) >= 4 and tok not in {"many", "times", "twice", "repeat", "again", "enter", "entered", "visit", "visited", "show", "truck", "vehicle"})
        ]
        targets = specific or repeats
        if targets:
            for e in targets[:3]:
                related_entities.append(e.entity_id)
                visits_txt = ", ".join(f"Visit #{v['visit']}: {v['zone_name']} at {v['clock_time']} [{v['frame_id']}]" for v in e.visit_history)
                answer_parts.append(f"{e.canonical_label} ({e.entity_id}) was recorded {e.visit_count} time(s) across {e.total_frames} frame(s): {visits_txt}.")
                for v in e.visit_history:
                    if v["frame_id"] not in cited_ids:
                        cited_ids.append(v["frame_id"])
        else:
            answer_parts.append("No entity returned for a repeat visit in this mission timeline.")

    # Intent 3: What objects were in the video?
    elif any(k in ql for k in ("what objects", "list objects", "all objects", "what was in", "detected", "seen in the video")):
        steps.append("Matched intent: object_inventory -> aggregating EntityMemoryStore + suppressed sensor artifacts")
        if bundle.entities:
            grouped: dict[str, list[str]] = {}
            for e in bundle.entities:
                grouped.setdefault(e.obj_class.value, []).append(
                    f"{e.canonical_label} ({e.entity_id}, {e.visit_count} visit{'s' if e.visit_count != 1 else ''}, {e.first_seen_time}–{e.last_seen_time})"
                )
                related_entities.append(e.entity_id)
                if e.first_seen_frame not in cited_ids:
                    cited_ids.append(e.first_seen_frame)
            lines = [f"{cls.title()}s: " + "; ".join(items) for cls, items in grouped.items()]
            answer_parts.append("Tracked objects across the mission — " + " | ".join(lines) + ".")
        else:
            answer_parts.append("No persistent objects were tracked across this mission.")
        noise_sup = [s for s in bundle.suppressed_alerts if s.rule_id == "SUP-NOISE"]
        if noise_sup:
            answer_parts.append(f"Additionally, {len(noise_sup)} environmental/noise artifact(s) were filtered out (e.g., {noise_sup[0].message}).")

    # Intent 4: Suppressed / false positives / why no alert
    elif any(k in ql for k in ("suppress", "false positive", "ignore", "filter", "why no alert", "guard", "noise", "shadow")):
        steps.append("Matched intent: suppression_audit -> inspecting suppressed_alerts trace")
        if bundle.suppressed_alerts:
            items = [f"{s.title} at {s.zone_name} ({s.clock_time}) [{s.frame_id}] — {s.suppression_reason}" for s in bundle.suppressed_alerts[:5]]
            answer_parts.append(f"SentinelDock suppressed {len(bundle.suppressed_alerts)} non-actionable signal(s): " + "; ".join(items) + ".")
            for s in bundle.suppressed_alerts[:5]:
                if s.frame_id not in cited_ids:
                    cited_ids.append(s.frame_id)
        else:
            answer_parts.append("No events were suppressed during this mission.")

    # Intent 5: Recommendations / what should we do
    elif any(k in ql for k in ("recommend", "action", "what should", "next step", "respond", "mitigate")):
        steps.append("Matched intent: operator_recommendations -> ranking by severity")
        answer_parts.append("Top recommended actions: " + " | ".join(bundle.recommendations[:4]))
        for a in sorted(bundle.alerts, key=lambda x: 0 if x.severity == Severity.CRITICAL else 1)[:4]:
            if a.frame_id not in cited_ids:
                cited_ids.append(a.frame_id)
            related_alerts.append(a.alert_id)

    # Intent 6: Alerts / critical / emergency / battery / fire
    elif any(k in ql for k in ("alert", "critical", "emergency", "danger", "threat", "loiter", "battery", "fire", "smoke", "tailgat")):
        steps.append("Matched intent: alert_query -> filtering alerts + hybrid frame index")
        relevant = bundle.alerts
        if "critical" in ql:
            relevant = [a for a in relevant if a.severity == Severity.CRITICAL]
        elif "battery" in ql:
            relevant = [a for a in relevant if "BATTERY" in a.rule_id]
        elif "fire" in ql or "smoke" in ql:
            relevant = [a for a in relevant if a.category == "safety"]
        elif "loiter" in ql:
            relevant = [a for a in relevant if a.rule_id == "SEC-LOITERING"]
        elif "tailgat" in ql:
            relevant = [a for a in relevant if a.rule_id == "SEC-TAILGATE"]
        if relevant:
            summaries = [f"[{a.severity.value}] {a.message} [{a.frame_id}]" for a in relevant[:5]]
            answer_parts.append(f"Found {len(relevant)} matching alert(s): " + " ".join(summaries))
            for a in relevant[:5]:
                related_alerts.append(a.alert_id)
                related_entities.extend(a.entity_ids)
                if a.frame_id not in cited_ids:
                    cited_ids.append(a.frame_id)
        else:
            answer_parts.append("No alerts matched those specific criteria in this mission.")

    # Fallback: Hybrid Frame Index search (FTS5 BM25 + TF-IDF Cosine + RRF)
    if not answer_parts:
        start_t, end_t = _extract_time_window(q)
        zone_filter = next((zid for zid, z in ZONES.items() if zid.replace("_", " ") in ql or z.name.lower() in ql), None)
        obj_filter = None
        for kw, cls in [("truck", "truck"), ("f150", "f150"), ("van", "van"), ("suv", "suv"), ("car", "vehicle"), ("vehicle", "vehicle"), ("person", "person"), ("people", "person"), ("dog", "dog"), ("deer", "deer"), ("animal", "animal"), ("fire", "fire"), ("smoke", "smoke")]:
            if kw in ql:
                obj_filter = cls
                break
        steps.append(f"Matched intent: hybrid_index_search (query='{q}', obj={obj_filter}, zone={zone_filter}, window={start_t}-{end_t})")
        results = index.search(
            SearchQuery(
                mission_id=bundle.mission_id,
                query=q,
                object_class=obj_filter,
                zone_id=zone_filter,
                start_time=start_t,
                end_time=end_t,
                limit=6,
            )
        )
        if not results and (obj_filter or zone_filter or start_t):
            # Retry without free-text restriction if structured filters hit
            results = index.search(
                SearchQuery(
                    mission_id=bundle.mission_id,
                    query="",
                    object_class=obj_filter,
                    zone_id=zone_filter,
                    start_time=start_t,
                    end_time=end_t,
                    limit=6,
                )
            )
        if results:
            lines = [f"[{r.frame_id} · {r.clock_time}] {r.log_entry}" for r in results[:5]]
            answer_parts.append(f"Found {len(results)} matching indexed frame(s): " + " | ".join(lines))
            for r in results[:5]:
                cited_ids.append(r.frame_id)
                related_entities.extend(r.entity_ids)
        else:
            answer_parts.append(f"No indexed frames matched '{q}'. Try asking about vehicles, people, alerts, suppressed events, or a zone like Main Gate or Garage.")

    draft_answer = " ".join(answer_parts)
    mode = "grounded_deterministic"
    conf = 0.92 if cited_ids else 0.65

    # Optional Gemini polish strictly grounded on the retrieved evidence
    if api_key and cited_ids:
        evidence_lines = []
        for fid in cited_ids[:6]:
            f = next((x for x in bundle.frames if x.frame_id == fid), None)
            if f:
                evidence_lines.append(f"[{f.frame_id}] {f.clock_time} | {f.zone_name} | {f.enriched_description}")
        if bundle.entities:
            evidence_lines.append("ENTITY MEMORY: " + "; ".join(f"{e.entity_id}={e.canonical_label} ({e.visit_count} visits)" for e in bundle.entities[:8]))
        gemini_ans = await synthesize_qa_with_gemini(q, "\n".join(evidence_lines), api_key)
        if gemini_ans:
            draft_answer = gemini_ans
            mode = "gemini_synthesized"
            steps.append("Synthesized final response via Gemini API using retrieved citations only.")

    return QAResponse(
        question=q,
        answer=draft_answer,
        confidence=conf,
        mode=mode,  # type: ignore[arg-type]
        cited_frames=[_cite_dict(bundle, fid) for fid in dict.fromkeys(cited_ids)],
        related_entities=list(dict.fromkeys(related_entities)),
        related_alerts=list(dict.fromkeys(related_alerts)),
        reasoning_steps=steps,
    )
