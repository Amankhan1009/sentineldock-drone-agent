"""Cross-frame Entity Re-Identification and Episodic Property Memory.

Tracks recurring vehicles, people, animals, and hazards across a mission timeline so the
agent remembers earlier sightings (e.g., "Blue Ford F150 entered twice today"), measures
continuous dwell time for loitering detection, and surfaces multi-zone movement trajectories.
"""

from __future__ import annotations

import math
from typing import Optional

from backend.schemas import Detection, EntityTrack, ObjectClass

# Gap threshold (seconds) after which re-seeing the same entity counts as a new visit.
NEW_VISIT_GAP_SEC = 600  # 10 minutes
# Distance threshold (meters) within which continuous tracks link strongly by location.
LOCAL_PROXIMITY_M = 28.0


def _norm(val: Optional[str]) -> str:
    return (val or "").strip().lower()


def _signature_key(det: Detection) -> Optional[str]:
    """Build a lightweight deterministic appearance key for re-ID."""
    if det.obj_class == ObjectClass.NOISE:
        return None
    if det.appearance_tag:
        return f"tag:{_norm(det.appearance_tag)}"
    if det.plate_hint:
        return f"plate:{_norm(det.plate_hint)}"
    if det.obj_class == ObjectClass.VEHICLE:
        color = _norm(det.color)
        make_model = _norm(det.make_model) or _norm(det.subtype) or _norm(det.label)
        return f"veh:{color}:{make_model}"
    if det.obj_class == ObjectClass.PERSON:
        color = _norm(det.color)
        subtype = _norm(det.subtype) or _norm(det.label)
        return f"per:{color}:{subtype}"
    if det.obj_class == ObjectClass.HAZARD:
        subtype = _norm(det.subtype) or _norm(det.label)
        return f"haz:{subtype}"
    return f"ani:{_norm(det.subtype) or _norm(det.label)}"


class EntityMemoryStore:
    """Maintains persistent cross-frame entity tracks across a single mission."""

    def __init__(self) -> None:
        self.tracks: dict[str, EntityTrack] = {}
        self._sig_to_id: dict[str, str] = {}
        self._counters: dict[str, int] = {
            "VEH": 0,
            "PER": 0,
            "HAZ": 0,
            "ANI": 0,
        }

    def _prefix(self, obj_class: ObjectClass) -> str:
        return {
            ObjectClass.VEHICLE: "VEH",
            ObjectClass.PERSON: "PER",
            ObjectClass.HAZARD: "HAZ",
            ObjectClass.ANIMAL: "ANI",
        }.get(obj_class, "OBJ")

    def _next_id(self, obj_class: ObjectClass) -> str:
        p = self._prefix(obj_class)
        self._counters[p] = self._counters.get(p, 0) + 1
        return f"{p}-{self._counters[p]:03d}"

    def _match_track(self, det: Detection, epoch_sec: int, zone_id: str) -> Optional[EntityTrack]:
        sig = _signature_key(det)
        if not sig:
            return None

        # 1. Exact appearance signature / plate / explicit tag match
        if sig in self._sig_to_id:
            tid = self._sig_to_id[sig]
            return self.tracks[tid]

        # 2. Spatial-temporal fallback for closely matching same-class detections
        best: Optional[EntityTrack] = None
        best_dist = LOCAL_PROXIMITY_M
        for track in self.tracks.values():
            if track.obj_class != det.obj_class:
                continue
            dt = epoch_sec - track.last_seen_epoch
            if dt < 0 or dt > 240:
                continue
            if det.color and track.color and _norm(det.color) != _norm(track.color):
                continue
            if det.subtype and track.subtype and _norm(det.subtype) != _norm(track.subtype):
                continue
            if det.authorized != track.authorized:
                continue
            dist = math.hypot(det.x - track.last_x, det.y - track.last_y)
            if dist < best_dist and (zone_id == track.last_zone or dist < 16.0):
                best_dist = dist
                best = track
        return best

    def update(
        self,
        det: Detection,
        frame_id: str,
        clock_time: str,
        epoch_sec: int,
        zone_id: str,
        zone_name: str,
    ) -> tuple[Optional[EntityTrack], dict]:
        """Update memory with a detection and return (track, transition_info)."""
        sig = _signature_key(det)
        if not sig:
            return None, {"is_new": False, "is_new_visit": False, "dwell_sec": 0, "prev_zones": [], "prev_times": []}

        track = self._match_track(det, epoch_sec, zone_id)

        if track is None:
            eid = self._next_id(det.obj_class)
            canonical = det.label
            track = EntityTrack(
                entity_id=eid,
                obj_class=det.obj_class,
                canonical_label=canonical,
                color=det.color,
                subtype=det.make_model or det.subtype,
                authorized=det.authorized,
                first_seen_frame=frame_id,
                last_seen_frame=frame_id,
                first_seen_time=clock_time,
                last_seen_time=clock_time,
                first_seen_epoch=epoch_sec,
                last_seen_epoch=epoch_sec,
                total_frames=1,
                visit_count=1,
                zones_visited=[zone_id],
                frame_ids=[frame_id],
                visit_history=[
                    {
                        "visit": 1,
                        "frame_id": frame_id,
                        "clock_time": clock_time,
                        "zone_id": zone_id,
                        "zone_name": zone_name,
                        "epoch_sec": epoch_sec,
                    }
                ],
                current_dwell_sec=0,
                max_dwell_sec=0,
                last_x=det.x,
                last_y=det.y,
                last_zone=zone_id,
                avg_confidence=round(det.confidence, 3),
                is_repeat_visitor=False,
                risk_score=10.0 if not det.authorized else 2.0,
            )
            self.tracks[eid] = track
            self._sig_to_id[sig] = eid
            return track, {
                "is_new": True,
                "is_new_visit": False,
                "visit_count": 1,
                "dwell_sec": 0,
                "prev_zones": [],
                "prev_visit_summary": None,
                "consecutive_frames": 1,
                "zone_changed": False,
            }

        # Existing entity re-identified!
        dt = max(0, epoch_sec - track.last_seen_epoch)
        prev_zones = list(track.zones_visited)
        prev_zone = track.last_zone
        zone_changed = zone_id != prev_zone
        is_new_visit = False
        prev_visit_summary = None

        # A distinct repeat visit occurs when the entity returns after leaving for >=10 min
        # or re-enters from a non-adjacent exit/different visit window.
        if dt >= NEW_VISIT_GAP_SEC:
            is_new_visit = True
            prev_last = track.visit_history[-1]
            prev_visit_summary = f"{prev_last['zone_name']} at {prev_last['clock_time']}"
            track.visit_count += 1
            track.is_repeat_visitor = True
            track.current_dwell_sec = 0
            track.visit_history.append(
                {
                    "visit": track.visit_count,
                    "frame_id": frame_id,
                    "clock_time": clock_time,
                    "zone_id": zone_id,
                    "zone_name": zone_name,
                    "epoch_sec": epoch_sec,
                }
            )
        else:
            # Continuous presence in same zone accumulates dwell time; moving resets local dwell.
            if zone_changed:
                track.current_dwell_sec = 0
            else:
                # Count minimum step so two consecutive frames at different times accumulate meaningfully
                track.current_dwell_sec += dt
            track.max_dwell_sec = max(track.max_dwell_sec, track.current_dwell_sec)

        # Update running averages & trajectory metadata
        n = track.total_frames
        track.avg_confidence = round((track.avg_confidence * n + det.confidence) / (n + 1), 3)
        track.total_frames = n + 1
        track.last_seen_frame = frame_id
        track.last_seen_time = clock_time
        track.last_seen_epoch = epoch_sec
        track.last_x = det.x
        track.last_y = det.y
        track.last_zone = zone_id
        if zone_id not in track.zones_visited:
            track.zones_visited.append(zone_id)
        if frame_id not in track.frame_ids:
            track.frame_ids.append(frame_id)
        # Keep authorized flag sticky only if verified earlier
        if det.authorized:
            track.authorized = True

        # Ensure signature alias points to this track
        self._sig_to_id[sig] = track.entity_id

        # Dynamic risk score bump on repeats / long dwell
        risk = track.risk_score
        if is_new_visit and not track.authorized:
            risk += 18.0
        elif is_new_visit:
            risk += 12.0
        if track.current_dwell_sec >= 90 and not track.authorized:
            risk += 15.0
        track.risk_score = min(100.0, round(risk, 1))

        return track, {
            "is_new": False,
            "is_new_visit": is_new_visit,
            "visit_count": track.visit_count,
            "dwell_sec": track.current_dwell_sec,
            "prev_zones": prev_zones,
            "prev_visit_summary": prev_visit_summary,
            "consecutive_frames": track.total_frames,
            "zone_changed": zone_changed,
            "dt_sec": dt,
        }

    def all_tracks(self) -> list[EntityTrack]:
        return sorted(
            self.tracks.values(),
            key=lambda t: (-t.risk_score, -t.visit_count, -t.total_frames, t.first_seen_epoch),
        )
