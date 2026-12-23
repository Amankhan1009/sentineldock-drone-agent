# SentinelDock — Technical Report
**FlytBase Hiring Assignment: Agentic AI Engineer**

> **Deliverable Note:** This markdown report is structured to be exported cleanly to PDF or pasted directly into a Google Doc for your public Drive link. Every metric, test count, and failure mode below was verified directly by executing code in this repository.

---

## 1. Executive Summary
**SentinelDock** is a working, deployed prototype of a **Drone Security Analyst Agent** for a docked autonomous drone monitoring a fixed property. Rather than treating every video frame in isolation or piping every frame blindly into an expensive VLM, SentinelDock uses a **dual-tier, memory-aware architecture**:
- **Tier 1 (Fast Deterministic Core):** Resolves telemetry against 11 geofenced property zones, tracks recurring entities across the full mission timeline (`EntityMemoryStore`), applies dwell-time and relational rules (loitering, tailgating, multi-actor breach, fire/smoke, low-battery RTD, high wind), and suppresses benign/noise signals with an auditable trail.
- **Tier 2 (Hybrid Index & Grounded Analyst):** Indexes every frame in **SQLite FTS5 (BM25)** fused with **TF-IDF/character-trigram cosine vector search (Reciprocal Rank Fusion)**, generates a grounded **one-sentence mission summary**, and answers follow-up questions with clickable frame citations. An optional live **Gemini API** integration activates when a user enters their own API key in Settings.

On our labeled 3-mission evaluation suite (48 frames), upgrading from a single-frame keyword baseline to the context-aware SentinelDock agent reduced frame-level false positives from **17 → 0 (100% reduction on the synthetic suite)**, cut total active alert volume by **34.3%** (35 → 23 alerts), recovered the repeat *Blue Ford F150* visit that both baselines missed (**1/1 vs 0/1**), and achieved **100% Hit@3 retrieval at 0.513 ms avg query latency**. Equally important, our **Adversarial Edge-Case Audit** deliberately exposed **1 real silent-drop bug** (which we fixed) and **2 remaining prototype limitations** (documented honestly in Section 5).

---

## 2. Approach, Design & Architecture
We broke the assignment into five composable stages (full Mermaid diagrams in [ARCHITECTURE.md](ARCHITECTURE.md)):

1. **Telemetry & Geofence Mapping:** Synchronized drone state (`x, y, altitude, heading, battery, wind, lux, visibility, weather, sensor_mode, gate_open`) maps into 11 priority-ordered zones (`main_gate`, `garage`, `driveway`, `fuel_shed`, `loading_dock`, `warehouse_yard`, `north_fence`, `west_fence`, `south_lawn`, `drone_dock`, and exterior `east_road`). Restricted hours correctly wrap past midnight (e.g., `22:00–06:00`).
2. **Perception Adapter (Honest Multi-Source Support):**
   - *Simulated Structured Missions (default demo):* 3 missions totaling 48 frames with synchronized telemetry and spatial detections (rendered visually on an interactive SVG tactical property map).
   - *Real Video / Image Upload:* Client-side HTML5 `<canvas>` extracts keyframes from `.mp4/.mov/.webm` or images (zero server `ffmpeg` needed) and computes brightness, frame-diff motion score, and dominant color palette. Clearly labeled as `client_heuristic` unless a user adds a Gemini API key, in which case real multimodal object detection runs (`gemini_vlm`).
3. **Cross-Frame Entity Re-ID & Episodic Memory:** Tracks unique entities across time using explicit plate/appearance keys plus spatial-temporal proximity fallback. Distinguishes continuous local dwell time (loitering) from distinct return visits (`≥600s` absence gap). Example: *Blue Ford F150* at `Main Gate (08:12)` and `Garage (12:00)` links to the same track `VEH-001` with `visit_count=2`.
4. **Dual-Tier Alert & Suppression Engine:** Evaluates security, safety, contextual, and drone flight-safety rules. **Hard invariant:** safety hazards (smoke/fire) are *never* suppressed by fog or low-confidence gates. Every decision—active or suppressed—records a machine-readable `rule_trace` and actionable recommendation.
5. **Hybrid Frame-by-Frame Index & Grounded Q&A:** SQLite FTS5 BM25 (Porter stemming) + pure-Python TF-IDF word/character-3-gram cosine similarity fused via Reciprocal Rank Fusion (`k=40`), paired with structured filters (`object_class`, `zone_id`, `severity`, overnight-aware `start_time/end_time`).

---

## 3. Assumptions & Tool Choices
### Key Assumptions
- Fixed 100m×100m property geometry centered on Dock `DOCK-01` (`50m, 50m`).
- Return-visit threshold set to `600s` (10 min) gap between sightings; zone loitering thresholds range from `45s` (`fuel_shed`, `west_fence`, `drone_dock`) to `180s` (`loading_dock`, `south_lawn`).
- Preloaded demo missions use **simulated structured perception** so evaluators always experience deterministic, instant results without cold-start or API-key failures.

### Tool Choices & Trade-offs
| Decision | Choice | Why over Alternatives |
|---|---|---|
| Backend API | **FastAPI + Pydantic v2** | Strict schema validation, async support for optional VLM calls, auto-generated OpenAPI docs, tiny footprint. |
| Frame Index | **SQLite FTS5 + TF-IDF Cosine + RRF** | Zero external DB infrastructure (no Pinecone/Qdrant/Docker required on free hosting), real BM25 Porter stemming + trigram typo/morphological matching in **0.5 ms**. Production path migrates to Postgres+pgvector/Qdrant. |
| Frontend UI | **Self-contained ES Modules + Inline SVG** | Zero `npm` build failures, instant page load, razor-sharp Retina aerial property map with interactive bounding boxes, thermal/fog shaders, live FOV cone, and native Canvas video keyframe extraction. |
| Optional VLM | **Gemini REST API via `httpx`** | Multimodal JSON output in a single lightweight HTTP call; no heavy SDK dependencies. |
| Deployment | **Single Docker / Render Web Service** | One public link, always serves both API and tactical UI cleanly. |

---

## 4. Experimentation & Verified Results
All metrics below were produced directly by running `python3 -m eval.benchmark` (stored in `eval/results.json`).

### 4.1 Ablation Study (3 Missions, 48 Labeled Frames)
We evaluated **three progressively richer pipeline modes** on the exact same 48 frames (interactive toggle also live in the dashboard top bar):

| Variant | Precision | Recall | F1 | FP Frames | FN Frames | Active Alerts | Suppressed | Repeat ID | Avg Latency/f |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Baseline A: Keyword Rules** | 48.5% | 100.0% | 65.3% | 17 | 0 | 35 | 0 | 0/1 | 0.016 ms |
| **Baseline B: Geofence + Time** | 78.9% | 93.8% | 85.7% | 4 | 1 | 21 | 0 | 0/1 | 0.012 ms |
| **Proposed C: SentinelDock Agent** | **100.0%** | **100.0%** | **100.0%** | **0** | **0** | **23** | **16** | **1/1** | 0.057 ms |

> **Transparency Note:** Because the 3 demo missions' structured perception inputs were authored alongside the rule engine, Proposed C's 100% F1 validates *reasoning, geofencing, memory, and rule consistency*—**not** real-world computer vision accuracy under noisy VLM detections. Notice also why active alert count is slightly higher in Proposed C (23) than Baseline B (21): on multi-threat emergency frames (`F-025`, `E-006`, `E-007`, `E-010`), Proposed C properly emits *both* the primary security/safety alert *and* the distinct telemetry/multi-actor alert (e.g., `SEC-LOITERING` + `TEL-LOW-BATTERY`).

### 4.2 Hybrid Frame Index Retrieval Benchmark (`daily_perimeter_24h`)
- **Engine:** `SQLite FTS5 (BM25) + TF-IDF/Char-3gram Cosine + RRF`
- **Queries tested:** 6 natural-language queries (`"show all truck events"`, `"Blue Ford F150 garage"`, `"person loitering main gate midnight"`, `"battery low return to dock"`, `"white delivery van loading dock"`, `"security guard north fence"`)
- **Hit@3:** **100%** (6/6)
- **Average Query Latency:** **0.513 ms**

### 4.3 Representative Outputs
- **Log:** `"Blue Ford F150 spotted at Garage, 12:00 (visit #2 today)."`
- **Alert (CRITICAL):** `"Person (dark hoodie) loitering at Main Gate, 00:01 (dwell 60s, seen in 2 frames)."` → *Action: Activate drone spotlight and audible deterrence warning, verify gate/door lock remotely, and alert on-call security.*
- **One-Sentence Summary (`daily_perimeter_24h`):** *"Across 26 frames (06:15–00:09), SentinelDock monitored 24h Perimeter Watch and flagged a repeat Blue Ford F150 (2 visits across Main Gate and Garage), midnight/after-hours loitering at Main Gate (00:01), and a low-battery RTD warning (00:06), while suppressing 12 benign or low-confidence event(s)."*

---

## 5. Adversarial Edge-Case Audit & Real Bug Caught
To avoid suspicious "perfect demo" reporting, we wrote 4 adversarial boundary probes in `eval/benchmark.py`:

| Edge-Case Probe | Expected | Observed | Status | Engineering Takeaway |
|---|---|---|---|---|
| Identical-model vehicles without plate/embedding | 2 distinct tracks | 1 track; `repeat_alert=True` | **LIMITATION** | Without CLIP/OSNet visual embeddings or LPR plates, fallback signature key collides on identical color+make/model. |
| Low-confidence smoke (0.39) near Fuel Shed in fog | Escalate safety alert | `safety_alerts=1` | **PASS** | Zero-suppression carve-out prevents fog confidence gating from masking early fires. |
| Authorized guard at 22:05 (5 min past 22:00 shift) | Verify shift handover (never silent drop) | `active_alerts=1 (CTX-OFF-SHIFT-AUTH)` | **PASS (after fix)** | **Real bug caught!** Initially produced `0 active, 0 suppressed` (silent drop). Added `CTX-OFF-SHIFT-AUTH` LOW audit verification rule. |
| Misclassified shadow at 0.52 conf (above 0.48 gate) | Await 2nd-frame confirmation | `active_alerts=1 (HIGH)` | **LIMITATION** | Single-frame after-hours person rule fires immediately at 0.52 conf; a 2-frame hysteresis window reduces borderline FPs. |

---

## 6. Testing & Verification
- **Automated Pytest Suite (`18/18 passed`):**
  - `tests/test_pipeline.py`: geofence resolution, midnight wrap-around restricted hours, repeat Blue Ford F150 re-ID, midnight loitering escalation, benign/noise suppression, tailgating + multi-actor breach + fire + high wind, fog stress test + thermal fusion, baseline comparison.
  - `tests/test_index_and_qa.py`: `"show all truck events"`, overnight time window (`23:50–00:10`), zone+severity filter, grounded Q&A inventory/repeat/suppression queries.
  - `tests/test_api.py`: FastAPI `TestClient` checks across `/api/health`, `/`, `/api/missions`, ablation modes, `/api/search`, `/api/qa`, `/api/inject` + reset, `/api/upload-mission`, and `/api/experiments`.
- **Dynamic & Emergency Testing:** Live Injection Lab in the dashboard lets evaluators inject midnight loitering, repeat vehicles, fuel-shed smoke, low-battery+wind emergencies, tailgating, shadow noise, or custom free-form events and immediately inspect re-indexing & alerts.
- **Lint & Syntax:** `ruff check` passed with 0 errors; `node --check` passed on all 3 frontend ES modules.

---

## 7. AI Tool Usage & Engineering Process
*(Customize this section with your personal voice/exact prompts before exporting to PDF!)*
- Used an AI coding agent (**Antigravity / Gemini Helium (High)**) as an engineering partner under explicit architecture and zero-hallucination constraints.
- **How I directed the work:**
  1. Scoped the assignment rubric first — prioritized the 30% Experimentation & Innovation and 25% Reasoning & Scalability weights over building a bloated framework-heavy toy app.
  2. Chose a **dual-tier zero-dependency Python core + SQLite FTS5 hybrid index + self-contained SVG tactical UI** so the deployed link is fast, never relies on fragile API keys, and still supports real uploaded videos and optional live Gemini VLM calls.
  3. Insisted on **real measured ablation benchmarks** comparing 3 modes on the exact same frames rather than hand-waving accuracy claims.
  4. Added **Adversarial Edge-Case Probes** specifically to stress-test the agent — which caught the real `22:05` off-shift authorized guard silent-drop bug, fixed immediately with `CTX-OFF-SHIFT-AUTH`.
  5. Verified every claim with live `pytest`, `ruff`, `node --check`, and browser visual inspection.

---

## 8. New Tools / Techniques Learned & Explored
- **SQLite FTS5 + BM25 + Reciprocal Rank Fusion (RRF):** Combined lexical Porter-stemmed ranking with character-trigram TF-IDF cosine similarity for robust frame-by-frame search without running a separate vector database.
- **Client-side HTML5 `<canvas>` Video Keyframe Extraction:** Extracted keyframes and frame-diff motion/brightness heuristics directly in the browser so uploaded `.mp4/.webm` videos work on lightweight cloud containers without installing `ffmpeg`.
- **Multi-stage Agentic Verification:** Used adversarial unit probes to systematically audit where deterministic guardrails fail silently.

---

## 9. Next Steps (With More Time)
1. **Visual Re-ID Embeddings & LPR:** Replace the fallback color+model key with real cropped vehicle/person embeddings (`CLIP` / `OSNet`) + license-plate OCR (`PaddleOCR`) to eliminate Probe #1 collisions.
2. **2-Frame Temporal Hysteresis Window:** Require 2-frame confirmation for borderline `0.48–0.65` non-hazard detections to fix Probe #4.
3. **Real Public Aerial Surveillance Benchmark:** Evaluate a live VLM/YOLO-World pipeline against public drone datasets (e.g., VisDrone / Okutama-Action) for end-to-end vision + reasoning precision/recall.
4. **Live Roster & Access-Control Integration:** Connect `authorized` flags to real badge/delivery manifest APIs instead of static schedules.
5. **Fleet Scale Persistence:** Swap in-memory SQLite for TimescaleDB/ClickHouse + Qdrant/pgvector behind a Kafka/Redpanda telemetry stream.
