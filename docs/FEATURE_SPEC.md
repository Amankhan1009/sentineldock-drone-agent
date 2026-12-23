# Feature Specification — SentinelDock Drone Security Analyst Agent

## 1. Problem & Value to a Property Owner
A docked autonomous drone patrolling an industrial or residential estate generates continuous telemetry and video every day. Without an intelligent analyst layer, property owners face two opposite failure modes:
1. **Missed context across time:** Raw single-frame alerts cannot tell that *"the same blue Ford F150 entered twice today"* or that *"an unknown person has been pacing near the Main Gate keypad for 4 minutes."*
2. **Alert fatigue:** Naive motion/object detectors spam operators with tree shadows, passing cars on public roads, stray animals, and scheduled security guard patrols—causing real midnight intrusions or early fire hazards to be ignored.

**SentinelDock** turns raw drone telemetry and video frames into a calm, auditable security analyst that:
- Logs meaningful events with spatial, temporal, and entity context.
- Immediately escalates genuine security, safety, and flight-health threats with concrete operator recommendations.
- Remembers entities across the entire day and makes every frame instantly searchable in plain English.

## 2. Target Users
- **Property Owners / Facility Managers:** Want a one-sentence daily digest, reliable critical alerts, and zero alarm spam.
- **Security Operators (SOC):** Want exact timestamps, clickable frame evidence, rule traces, and recommended immediate actions (spotlight, gate lock, RTD handoff, fire dispatch).

## 3. Core Functional Requirements
1. **Synchronized Telemetry + Frame Ingestion & Contextual Logging**
   - Ingest drone telemetry (position, altitude, heading, battery, wind, visibility, weather, sensor mode, dock/gate state) alongside visual frame descriptions/detections (or real uploaded video/image keyframes).
   - Map detections to geofenced property zones and log concise contextual entries (e.g., `"Blue Ford F150 spotted at Garage, 12:00 (visit #2 today)."`).
2. **Cross-Frame Memory & Dual-Tier Rule-Based Alerting**
   - Maintain persistent entity tracks to count distinct return visits (`≥10 min` gap), track continuous zone dwell time for loitering, and catch relational events (tailgating behind an authorized vehicle, multi-actor fence breaches).
   - Enforce deterministic safety alerts with **zero suppression** (smoke/fire near sensitive zones, low battery RTD, high wind) while suppressing exterior public road traffic, scheduled guard patrols, authorized daytime deliveries, animals, and low-confidence environmental artifacts.
   - Surface off-shift authorized anomalies (`CTX-OFF-SHIFT-AUTH`) instead of silently dropping them.
3. **Queryable Frame-by-Frame Index & Grounded Q&A**
   - Index every processed frame for sub-millisecond retrieval by time window (including overnight wrap-around such as `23:50–00:10`), object class, zone, severity, or free-text query (e.g., `"show all truck events"`).
   - Provide a one-sentence mission summary and answer follow-up questions with verifiable frame ID citations.

## 4. Non-Goals (Prototype Scope)
- Real-time MAVLink/RTK drone flight control actuation (recommendations are advisory, human-in-the-loop).
- Persistent multi-tenant cloud auth or database migrations (in-memory SQLite FTS5 per mission suffices for the prototype; production path documented in `ARCHITECTURE.md`).
- Training custom object detectors from scratch.

## 5. Success Metrics
- **False-positive suppression** on benign patrol/noise traps without missing critical threats.
- **Repeat-visitor detection** (cross-zone, multi-hour return tracking).
- **Sub-10 ms retrieval latency** on frame-by-frame hybrid index queries.
- **100% grounded citations** in Q&A answers (no unverified frame claims).
