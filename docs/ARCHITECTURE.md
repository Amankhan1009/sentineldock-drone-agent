# Architecture — SentinelDock Drone Security Analyst Agent

## 1. Design Philosophy: Dual-Tier Fast + Deep Pipeline
Sending every raw drone video frame to a heavy Vision-Language Model (VLM) is slow, expensive, and noisy at fleet scale. SentinelDock separates **deterministic spatial-temporal reasoning** (sub-millisecond, zero API cost, auditable rule traces) from **optional VLM semantic perception & synthesis** (invoked selectively on escalated frames, real uploads, or natural-language Q&A when a Gemini API key is provided).

## 2. Prototype Data Pipeline
```mermaid
flowchart LR
    subgraph Ingest["1. Ingestion Layer"]
        T["Drone Telemetry<br/>(x,y,alt,bat,wind,lux,vis,gate)"]
        V["Video Frames / Captions<br/>(Simulated Missions · Injection · Canvas Upload)"]
    end

    subgraph Core["2. Five-Stage Agent Pipeline (Python / FastAPI)"]
        S1["Stage 1: Geofence &<br/>Schedule Resolver<br/>(11 Property Zones)"]
        S2["Stage 2: Perception Adapter<br/>(Structured / Signal Heuristics /<br/>Optional Gemini Vision)"]
        S3["Stage 3: Cross-Frame<br/>Entity Re-ID & Memory<br/>(Visits, Dwell, Trajectory)"]
        S4["Stage 4: Dual-Tier Rule &<br/>Suppression Engine<br/>(Security, Safety, Flight, Trace)"]
        S5["Stage 5: Hybrid Frame Index<br/>(SQLite FTS5 BM25 +<br/>TF-IDF/3-gram Cosine + RRF)"]
    end

    subgraph Serve["3. Serving & Interaction Layer"]
        API["FastAPI REST API"]
        QA["Grounded Q&A Agent<br/>(Citations + Optional Gemini)"]
        UI["Tactical Web Dashboard<br/>(SVG Map, Timeline, Search, Lab, Eval)"]
    end

    T --> S1
    V --> S2
    S1 --> S3
    S2 --> S3
    S3 --> S4
    S4 --> S5
    S5 --> API
    S5 --> QA
    QA --> API
    API --> UI
```

## 3. Core Components
| Component | File | Responsibility |
|---|---|---|
| Property Map & Geofences | `backend/property_map.py` | 100m×100m coordinate grid, 11 priority-ordered geofence zones (`main_gate`, `garage`, `fuel_shed`, `north_fence`, `east_road`, etc.), overnight wrap-around restricted hours, authorized schedules. |
| Entity Re-ID & Memory | `backend/reid_memory.py` | Maintains `EntityTrack` state per entity across a mission. Links sightings via explicit plate/tag/appearance keys plus spatial-temporal proximity fallback. Separates continuous dwell time from distinct return visits (`≥600s` gap). |
| Rule & Suppression Engine | `backend/rules.py` | Implements 3 selectable ablation modes (`baseline_keyword`, `baseline_geofence`, `context_agent`). Produces severity-ranked alerts with explicit `rule_trace` arrays, concrete operator recommendations, and auditable `suppressed_events`. |
| Hybrid Frame Index | `backend/index.py` | Per-mission SQLite in-memory database with **FTS5 BM25** full-text ranking (Porter stemmer) fused via **Reciprocal Rank Fusion (RRF, k=40)** with pure-Python **TF-IDF word + character-3-gram cosine similarity**, plus structured SQL filters. |
| Grounded Q&A Agent | `backend/qa_agent.py` | Intent router (`mission_summary`, `repeat_visitor_memory`, `object_inventory`, `suppression_audit`, `operator_recommendations`, `alert_query`, fallback hybrid search). Returns frame ID citations and optional Gemini synthesis strictly bounded to retrieved evidence. |
| Live Upload / VLM Adapter | `backend/vlm_client.py` + `app.js` | Client-side HTML5 `<canvas>` extracts up to 10 keyframes from `.mp4/.mov/.webm` videos or images (no server `ffmpeg` needed) and computes brightness, frame-diff motion, and dominant color bands. When a user provides a Gemini API key, calls Gemini Vision REST API for real object detection. |

## 4. Production Fleet-Scale Evolution
```mermaid
flowchart TB
    D["100–1,000 Docked Drones<br/>(RTSP/WebRTC + MAVLink Telemetry)"] --> E["Edge Node at Dock<br/>(Tier-1 Detector, Motion Gate,<br/>Geofence Filter, 8% Escalation)"]
    E -->|Telemetry + Alerts| K["Kafka / Redpanda Event Bus"]
    E -->|Keyframes / Clips| S3["Object Storage (S3/GCS)<br/>Lifecycle: Hot 30d -> Glacier"]
    E -->|Escalated Ambiguous Frames| VLM["Autoscaled VLM Worker Pool<br/>(Gemini / Self-Hosted Qwen-VL)"]
    VLM --> K
    K --> TS["TimescaleDB / ClickHouse<br/>(Telemetry & Alert Time-Series)"]
    K --> VEC["Postgres+pgvector or Qdrant<br/>(CLIP/SigLIP Frame Embeddings)"]
    TS --> SOC["FlytBase SOC Console +<br/>PagerDuty / Gate / Spotlight APIs"]
    VEC --> SOC
```

### Scale Estimates (Explicit Assumptions)
Assuming 6 patrol hours/drone/day, 1 FPS sampling, 120 KB JPEG frame, 1.5 KB index row, and ~\$0.00015 per escalated VLM frame:
- **10 drones (1 FPS, 8% escalation):** 216,000 frames/day → ~\$2.59/day VLM cost (vs ~\$32.40/day naive 100%) → ~740 GB hot storage (30 days).
- **100 drones (1 FPS, 8% escalation):** 2.16M frames/day → ~\$25.92/day VLM cost (vs ~\$324/day naive) → ~7.4 TB hot storage (30 days).
- **1,000 drones (1 FPS, 8% escalation):** 21.6M frames/day → ~\$259/day VLM cost (vs ~\$3,240/day naive) → ~74 TB hot storage (30 days).

*(Interactive sliders in the dashboard's **Experiments & Scale** tab let reviewers recompute these live.)*
