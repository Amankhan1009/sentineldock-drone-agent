# SentinelDock — Complete Project Guide, Interview Prep & LinkedIn Kit

> **Private study & showcase guide for Md Aman Alam.**  
> **Live App:** https://sentineldock-drone-agent.onrender.com/  
> **GitHub:** https://github.com/Amankhan1009/sentineldock-drone-agent  
> **PDF Report:** `docs/SentinelDock_Report.pdf`

---

## 1. Quick Pitches (How to Explain SentinelDock to Anyone)

### 10-Second Version (Casual / Recruiter Screen)
> "SentinelDock is a Drone Security Analyst Agent for a docked autonomous drone. Instead of spamming a property owner with raw motion alerts, it combines drone telemetry with video events, remembers recurring vehicles and people across the whole day, suppresses predictable noise, raises real security and safety threats immediately, and lets you search every frame or ask follow-up questions in plain English."

### 30-Second Version (Hiring Manager / LinkedIn Bio)
> "When a docked drone patrols a site all day, naive detectors fail in two ways: they have no memory across time (so they miss that the same blue Ford F150 came back twice) and they flood operators with false alarms (tree shadows, cars outside the fence, scheduled guards). I built **SentinelDock** using a dual-tier architecture—a fast, deterministic Python core for geofencing, cross-frame entity memory, rule-based alerting, and hybrid SQLite FTS5 + TF-IDF search, paired with optional live Gemini Vision when a key is supplied. On a 48-frame labeled benchmark, it cut false-positive frames from **17 down to 0** vs. a naive keyword baseline and cut total alert volume by **34.3%**, while answering follow-up questions with clickable frame citations in milliseconds."

---

## 2. What SentinelDock Actually Does (End-to-End Flow)

Every frame arriving at the system passes through **5 stages**:

1. **Telemetry & Geofence Mapping (`backend/property_map.py`)**
   - Takes drone state: coordinates `(x, y)` on a `100m × 100m` property map, altitude, heading, speed, battery %, wind speed, GPS HDOP, ambient light (`lux`), visibility (`0–1`), weather, sensor mode (`rgb`, `low_light`, `thermal_fusion`), dock status (`docked`, `airborne`, `returning`), and gate barrier state (`open`/`locked`).
   - Resolves coordinates onto **11 priority-ordered geofence zones**: `drone_dock`, `fuel_shed`, `main_gate`, `garage`, `loading_dock`, `warehouse_yard`, `west_fence`, `north_fence`, `south_lawn`, `driveway`, and the exterior public road `east_road`.
   - Handles **midnight wrap-around restricted hours** (e.g., `22:00–06:00`), so `00:01` at Main Gate is properly recognized as restricted after-hours.

2. **Perception Adapter (`backend/missions.py`, `backend/vlm_client.py`, `backend/static/app.js`)**
   - **Preloaded Demo Missions:** Uses **simulated structured detections** (`simulated_structured`) rendered visually on an interactive overhead SVG map so anyone opening the live URL gets instant deterministic results with zero API cost.
   - **Real Video / Image Uploads:** Browser HTML5 `<canvas>` extracts up to 10 keyframes from `.mp4/.mov/.webm` videos or images (no server `ffmpeg` needed) and computes brightness, frame-diff motion score, and dominant colors—honestly labeled `client_heuristic`.
   - **Optional Live Gemini VLM:** When a user pastes a Gemini API key into **Settings** (kept strictly in browser session memory and sent via `X-Gemini-Api-Key` header, never stored on the server), real multimodal object detection (`gemini_vlm`) runs on uploaded frames and Q&A can synthesize polished answers grounded strictly in retrieved evidence.

3. **Cross-Frame Entity Re-ID & Episodic Memory (`backend/reid_memory.py`)**
   - Stores persistent `EntityTrack` records across the mission timeline.
   - Links detections using explicit plate/appearance keys (plus a spatial-temporal proximity fallback).
   - **Key distinction:**
     - Staying in the same zone accumulates continuous **dwell time** (`current_dwell_sec`) for loitering detection.
     - Leaving and returning after **`≥600 seconds` (10 minutes)** increments **`visit_count`** and triggers repeat-visitor tracking (e.g., `VEH-001` *Blue Ford F150* entering Main Gate at `08:12` and returning to Garage at `12:00` = **Visit #2 today**).

4. **Dual-Tier Alert & Suppression Engine (`backend/rules.py`)**
   - Supports **3 selectable pipeline modes** so evaluators can compare them live:
     - **Baseline A (`baseline_keyword`):** naive single-frame triggers (no geofence, no memory, no suppression).
     - **Baseline B (`baseline_geofence`):** adds zone + time-of-day rules (still no memory, dwell, or suppression).
     - **Proposed C (`context_agent`):** full SentinelDock reasoning with:
       - **Security rules:** loitering (`SEC-LOITERING`), after-hours person (`SEC-NIGHT-PERSON`), perimeter breach (`SEC-PERIM-BREACH`), tailgating (`SEC-TAILGATE`), multi-actor intrusion (`SEC-MULTI-ACTOR`), thermal-confirmed concealed person (`SEC-THERMAL-PERSON`), perimeter vehicle creep (`SEC-PERIM-VEH`).
       - **Safety rules (zero-suppression invariant):** smoke/fire hazards (`SAF-FIRE`, `SAF-HAZARD`) are *never* silenced by fog or low confidence.
       - **Contextual rules:** repeat vehicle sighting (`CTX-REPEAT-VEHICLE`), off-shift authorized guard verification (`CTX-OFF-SHIFT-AUTH`).
       - **Flight-safety telemetry rules:** low battery Return-to-Dock (`TEL-LOW-BATTERY` at `≤20%`), high wind gust advisory (`TEL-HIGH-WIND` at `≥12 m/s`).
       - **Auditable suppression rules:** exterior public road (`SUP-EXTERIOR`), noise/shadow/glare (`SUP-NOISE`), low confidence `<0.48` without thermal (`SUP-LOW-CONF`), wildlife/pets (`SUP-ANIMAL`), scheduled guard shift (`SUP-GUARD-SHIFT`), authorized daytime delivery (`SUP-AUTH-DELIVERY`).
   - Every decision—active *or* suppressed—outputs a machine-readable `rule_trace` and actionable operator recommendation.

5. **Hybrid Frame-by-Frame Index & Grounded Q&A (`backend/index.py`, `backend/qa_agent.py`)**
   - Every frame is indexed in an in-memory **SQLite FTS5** database (Porter-stemmed BM25 ranking).
   - Paired with pure-Python **TF-IDF word + character-3-gram cosine similarity** (cutoff `0.10` to drop noise).
   - Combined via **Reciprocal Rank Fusion (`k=40`)** plus exact SQL filters (`object_class`, `zone_id`, `severity`, overnight-aware `start_time`/`end_time`, `entity_id`).
   - Grounded Q&A routes questions by intent (summary, repeat visits, object inventory, suppression audit, recommendations, alert filtering, fallback hybrid search) and returns **clickable frame citations** (`[F-010]`, `[F-022]`) plus an expandable reasoning trace.

---

## 3. All Features Across the 6 Dashboard Tabs

| Tab | What Users Can Do |
|---|---|
| **Command Center** | Live overhead SVG property map (11 zones, Dock pad, flight trajectory, camera FOV cone, animated drone, bounding boxes, **Auto / Thermal / Zones** toggles), threat-score timeline scrubber, **Play/Pause** mission playback, keyboard arrows + Spacebar, live telemetry grid, event log, per-stage timing breakdown, active alerts + suppressed decisions, and mission-wide filterable alert stream. |
| **Frame Index & Search** | Natural-language + structured filtering (`Object Class`, `Zone`, `Severity`, overnight-aware `From/To` times), quick query chips (`show all truck events`, etc.), relevance score, exact match reasons (`FTS5 BM25 #1`, `Semantic TF-IDF 0.64`), and click-to-jump back to the map. |
| **Entity Memory** | Track cards for every vehicle/person/animal/hazard showing `REPEAT ×N` badges, visit counts, frame counts, max dwell time, average confidence, risk score bar, zone path (`main_gate → driveway → garage`), and clickable visit chips. |
| **Analyst Q&A** | Chat interface answering follow-up questions strictly from indexed frames & memory, clickable frame citations, expandable reasoning trace, and optional live Gemini synthesis. |
| **Injection & Upload Lab** | **6 one-click emergency/noise presets** (`Midnight Loiterer`, `Repeat Blue Ford F150`, `Fuel Shed Smoke`, `Battery 11% + Wind 13.8 m/s`, `Main Gate Tailgate`, `Tree Shadow Noise`) + **Custom Event Builder** + **↺ Reset Mission** + **Real Video/Image Uploader** using browser Canvas sampling. |
| **Experiments & Scale** | Pure-SVG ablation charts, measured benchmark table (`Baseline A` vs `B` vs `Proposed C`), transparent synthetic-suite disclosure, **Adversarial Edge-Case Audit** table, Hybrid Retrieval benchmark, and interactive **Fleet Scaling & Cost Estimator** (`1 → 1,000` drones). |

### The 3 Preloaded Missions (48 Labeled Frames Total)
1. **`24h Perimeter Watch` (26 frames):** Morning launch, *Blue Ford F150* Visit #1 (`08:12`) and Visit #2 (`12:00`), guard patrol suppression (`09:30`), shadow noise suppression (`10:45`), exterior road car ignored (`18:45`), stray dog ignored (`21:10`), midnight Main Gate loitering (`00:00–00:06`), and `16%` low-battery RTD warning (`00:06`).
2. **`Emergency Response Drill` (12 frames):** Gate tailgating (`02:10`), two-person West Fence breach (`02:14`), Fuel Shed smoke → open flame (`02:18–02:19`), and `14.8 m/s` high-wind advisory (`02:21`).
3. **`Low-Light & Fog Stress Test` (10 frames):** Fog/glare noise traps, uncertain deer silhouette held for temporal check, creeping Black SUV confirmed across consecutive frames, and thermal-fusion detection of a concealed person behind the Garage (`04:18`).

---

## 4. Key Verified Numbers (Memorize These for Interviews!)

- **Ablation Benchmark (`eval/benchmark.py` → `eval/results.json`, 48 frames):**
  - **Baseline A (Keyword Rules):** `P=48.5%`, `R=100.0%`, `F1=65.3%`, **`17` FP**, `35` alerts, repeat ID `0/1`, `0.016 ms/frame`
  - **Baseline B (Geofence + Time):** `P=79.0%`, `R=93.8%`, `F1=85.7%`, **`4` FP**, `1` FN, `21` alerts, repeat ID `0/1`, `0.012 ms/frame`
  - **Proposed C (SentinelDock):** `P=100.0%`, `R=100.0%`, `F1=100.0%`, **`0` FP**, `0` FN, `23` alerts, `16` suppressed, repeat ID `1/1`, `0.057 ms/frame` *(~`0.39–0.47 ms/frame` live on Render free CPU with full FTS5 indexing)*
- **Alert volume reduction:** **`34.3%`** fewer total alerts than Baseline A (`35 → 23`), **100%** FP frame reduction on the synthetic suite (`17 → 0`).
- **Why 23 alerts in C vs. 21 in B?** Multi-threat frames (`F-025`, `E-006`, `E-007`, `E-010`) intentionally emit both the primary security/safety alert and the distinct telemetry/multi-actor alert.
- **Hybrid Retrieval Benchmark:** **`100% Hit@3` (6/6)**, **`0.513 ms` average query latency** locally.
- **Fleet Scale Math** *(6 patrol hrs/day, 1 FPS, 120 KB JPEG, 1.5 KB row, ~$0.00015 per escalated VLM frame)*:
  - **10 drones:** 216K frames/day → ~$2.59/day VLM (vs. ~$32 naive)
  - **100 drones:** 2.16M frames/day → ~$26/day VLM (vs. ~$324 naive)
  - **1,000 drones:** 21.6M frames/day → ~$259/day VLM (vs. ~$3,240 naive) → ~74 TB 30-day hot storage
- **Tests:** **`18/18` pytest tests passing** (`test_pipeline.py`, `test_index_and_qa.py`, `test_api.py`), `ruff` clean, `node --check` clean.
- **Walkthrough Video:** **`07:14`**, `1440×900`, H.264 MP4, real voiceover cleaned & normalized to `-16 LUFS`.

### Two Real Bugs Caught & Fixed (GREAT Interview Story!)
1. **Off-shift guard silent drop (`CTX-OFF-SHIFT-AUTH`):** My adversarial probe tested an authorized guard walking North Fence at `22:05` (5 minutes after the `22:00` shift end). On the first run it produced **`0 active alerts, 0 suppressed logs`**—it vanished silently! I fixed it by adding a `LOW` handover-verification rule (`CTX-OFF-SHIFT-AUTH`) so authorized activity outside shift hours is always audited.
2. **Search char 3-gram false match (`F-017`):** During live browser QA, `"show all truck events"` returned `F-017` (an empty night sweep saying *"no intrusions"*) because the 3-gram `"tru"` matched inside `"intrusions"`. Raising the TF-IDF cosine threshold from `0.04` to `0.10` eliminated that noise hit cleanly.

### Two Honest Remaining Limitations
1. **Identical-model Re-ID collision:** Without visual embeddings (`CLIP`/`OSNet`) or LPR plate OCR, two different blue Ford F150s with occluded plates merge into one track.
2. **Single-frame borderline shadow (`0.52` conf):** Fires a `HIGH` alert right above the `0.48` confidence gate. A 2-frame confirmation hysteresis window fixes this for non-hazards.

---

## 5. File Map (Quick Reference)
```text
backend/
  schemas.py          Pydantic v2 models (Telemetry, Detection, Alert, EntityTrack, etc.)
  property_map.py     11 geofence zones, overnight hours, authorized schedules
  missions.py         3 simulated missions (48 labeled frames) + ground truth
  reid_memory.py      EntityMemoryStore (visit counting, dwell time, trajectory, risk score)
  rules.py            3 ablation modes, security/safety/contextual/flight rules + rule traces
  index.py            SQLite FTS5 (BM25) + TF-IDF/3-gram cosine + RRF hybrid index
  pipeline.py         5-stage orchestrator, one-sentence summary, executive digest
  qa_agent.py         Intent-routed grounded Q&A with clickable frame citations
  vlm_client.py       Optional Gemini Vision & Text REST integration via httpx
  app.py              FastAPI server, /api/inject, /api/upload-mission, static UI
  static/             index.html, styles.css, map_renderer.js, charts.js, app.js
eval/
  benchmark.py        Ablation suite, retrieval benchmark, 4 adversarial edge-case probes
  results.json        Verified JSON output from benchmark.py
tests/
  test_pipeline.py    8 unit/integration tests on rules, memory & geofencing
  test_index_and_qa.py 4 tests on FTS5 hybrid search, midnight wrap & Q&A
  test_api.py         6 FastAPI TestClient endpoint tests
docs/
  FEATURE_SPEC.md, ARCHITECTURE.md, REPORT.md, REPORT.html, SentinelDock_Report.pdf
```

---

## 6. Top 12 Interview Questions & Crisp Answers

1. **Why didn't you send every frame straight to a VLM like GPT-4o or Gemini?**  
   *Cost, latency, and noise.* Most perimeter frames are empty or routine. At 1,000 drones and 1 FPS, calling a VLM on 100% of frames costs ~$3,240/day under our assumptions vs. ~$259/day when Tier-1 edge/rules escalate only the ambiguous ~8%. Plus deterministic rules give auditable `rule_trace` outputs and sub-millisecond latency.

2. **Your benchmark shows 100% F1 for Proposed C. Isn't that overfitting?**  
   *Yes, if you misrepresented it as real-world vision accuracy—which is why I disclosed it right in the UI and report.* Because those 48 frames use simulated structured detections designed with the rules, 100% F1 tests *reasoning, memory, and rule consistency*. That's also why I added 4 adversarial edge-case probes and still want to benchmark end-to-end against public drone video like VisDrone or Okutama-Action.

3. **How does the agent remember a Blue Ford F150 returning 4 hours later?**  
   `EntityMemoryStore` creates an `EntityTrack` (`VEH-001`) keyed by plate/appearance tag (with color+subtype+proximity fallback). On re-sighting, if the time gap `dt >= 600s`, it increments `visit_count`, logs a new entry in `visit_history`, and fires `CTX-REPEAT-VEHICLE`.

4. **How do you tell loitering apart from someone just walking past?**  
   Two signals inside `EntityMemoryStore` and `rules.py`: continuous local dwell time inside the same zone (`current_dwell_sec >= zone.loiter_threshold_sec`, e.g., `45s` at Fuel Shed/West Fence, `90s` at Main Gate) **or** `motion_state == "pacing"` across consecutive frames during restricted hours. Moving to another zone resets local dwell.

5. **Why SQLite FTS5 + TF-IDF instead of Pinecone/Qdrant?**  
   Zero external infra for a 2-day free-tier prototype, real Porter-stemmed BM25 ranking, character-3-gram partial matching, exact SQL filtering (including midnight-wrapping time windows), and `~0.5 ms` query speed. At 100–1,000 drones, I'd move to Postgres+`pgvector` or Qdrant with CLIP/SigLIP frame embeddings and TimescaleDB/ClickHouse.

6. **What is Reciprocal Rank Fusion (RRF) and why use it?**  
   BM25 scores and cosine similarity scores are on different scales. RRF combines their *ranks* using `sum(1 / (k + rank))` (here `k=40`), so a frame ranking strongly in both lexical and semantic search floats naturally to the top without brittle score-weight tuning.

7. **How do you prevent the Q&A agent from hallucinating?**  
   It retrieves evidence strictly from the indexed frames, `EntityMemoryStore`, and alert list first, returns exact cited frame IDs (`[F-010]`), exposes its reasoning trace, and—even when optional Gemini synthesis is turned on—instructs the model to cite only those retrieved frames.

8. **Why does fog never suppress a smoke or fire alert?**  
   Safety beats alert-fatigue reduction. In `rules.py`, `ObjectClass.HAZARD` bypasses the `<0.48` confidence gate completely—verified directly by Adversarial Probe #2 (`0.39` confidence smoke at Fuel Shed in fog still raises a safety alert).

9. **What happens if a user uploads a real `.mp4` video?**  
   Browser-side HTML5 `<canvas>` extracts up to 10 keyframes (zero server `ffmpeg` dependency!) and measures real brightness, frame-diff motion, and dominant colors—honestly tagged `client_heuristic`. If a Gemini API key is set in Settings, it sends each frame to Gemini Vision REST API for real object detection.

10. **What was a real bug you discovered during testing?**  
    Two great ones: the `22:05` off-shift authorized guard silent drop (fixed with `CTX-OFF-SHIFT-AUTH`) and the `"tru"`/`"intrusions"` character-trigram false search match (fixed by raising cosine cutoff `0.04 → 0.10`).

11. **What was genuinely new to you in this project?**  
    **Drone telemetry & geofence rule architecture**—thinking through docked vs. airborne vs. returning states, battery/wind flight-safety overrides, lighting-driven RGB → low-light → thermal switching, exterior road exclusion, and midnight-wrapping zone hours.

12. **How would you take this to production at FlytBase?**  
    Run Tier-1 detection (`YOLO`/`RT-DETR` + `ByteTrack`) + CLIP/OSNet Re-ID + PaddleOCR LPR on edge hardware at the dock; stream telemetry/events via Kafka/Redpanda; archive frames to S3 with lifecycle tiering; escalate only ambiguous/high-risk events (~8%) to an autoscaled VLM pool; store time-series in ClickHouse/TimescaleDB and frame embeddings in Qdrant/`pgvector`; integrate real badge/delivery manifest APIs.

---

## 7. Ready-to-Post LinkedIn Templates

### Option A — Punchy Builder Post (Recommended)
> Most drone security demos just pass video frames into a VLM and call it a day.
>
> When you actually think about a docked drone watching a property 24/7, two things break fast:
> 1. **No memory across time** — it never notices the same blue Ford F150 showed up twice today.
> 2. **Alert fatigue** — tree shadows, exterior road traffic, and scheduled guards drown out real midnight intrusions.
>
> Over the last 2 days, I built **SentinelDock** — a Drone Security Analyst Agent prototype combining synchronized telemetry, geofencing, cross-frame entity memory, and hybrid frame indexing.
>
> What it does:
> - **Dual-tier reasoning:** fast deterministic core (11 geofence zones, dwell-time loitering, tailgating, fire/smoke zero-suppression, low-battery RTD) + optional live Gemini VLM for real uploads
> - **Cross-frame Re-ID memory:** tracks repeat visits (≥10 min gap), dwell times, and zone trajectories
> - **Hybrid frame search:** in-memory SQLite FTS5 (BM25) + TF-IDF/3-gram cosine similarity fused with Reciprocal Rank Fusion (~0.5 ms avg query latency)
> - **Grounded Q&A + live ablation toggle:** switch between keyword rules, geofence rules, and the full context agent right in the UI
>
> What I learned testing my own rules:
> - Adversarial edge-case probes caught a real silent-drop bug (an authorized guard walking 5 min past shift end disappeared with 0 alerts and 0 audit logs) — fixed with a low-severity handover check.
> - Live browser QA caught a funny search bug where `"show all truck events"` matched `"no intrusions"` because of the `"tru"` character trigram!
>
> On our 48-frame labeled benchmark (synthetic structured perception, clearly disclosed in the report), moving from keyword rules to the context agent dropped false-positive frames from **17 → 0** and cut total alert volume by **34.3%**.
>
> **Try the live app (no login or API key needed):** https://sentineldock-drone-agent.onrender.com/  
> **GitHub + PDF Technical Report:** https://github.com/Amankhan1009/sentineldock-drone-agent
>
> *(Tip: scrub to `F-010` for the repeat truck, `F-022` in Thermal for midnight loitering, or inject `Fuel Shed Smoke` inside the Injection Lab!)*
>
> #AgenticAI #DroneTech #ComputerVision #FastAPI #SQLite #AIEngineering #BuildInPublic

### Option B — Short & Direct Post
> Built and deployed **SentinelDock** — a Drone Security Analyst Agent that pairs docked-drone telemetry with video events, tracks repeat visitors across a 24h timeline, suppresses predictable noise, and indexes every frame for sub-millisecond search & grounded Q&A.
>
> Built with **FastAPI**, **SQLite FTS5 + TF-IDF (Reciprocal Rank Fusion)**, **inline SVG tactical maps**, **browser Canvas video sampling**, and **optional live Gemini Vision**.
>
> Favorite part of the build: running adversarial edge-case probes to intentionally break my own rules — caught a silent-drop bug on off-shift guards and documented honest remaining limitations (like identical-vehicle Re-ID collisions without CLIP/LPR).
>
> Live demo: https://sentineldock-drone-agent.onrender.com/  
> Repo & PDF report: https://github.com/Amankhan1009/sentineldock-drone-agent
>
> Feedback welcome!
>
> #AgenticAI #Python #FastAPI #ComputerVision #Robotics #AI

### Best Visuals to Attach on LinkedIn
Upload these 3 screenshots as a **LinkedIn image carousel** (in this exact order!):
1. `docs/report_assets/01_command_center_f022.png` (scroll-stopper hero!)
2. `docs/report_assets/02_entity_memory.png` (`VEH-001 REPEAT ×2` story!)
3. `docs/report_assets/04_experiments_scale.png` (engineering rigor + honest audit!)

*(Post the GitHub & Render links either in the post body or in the first comment — LinkedIn sometimes gives slightly better reach when links sit in the first comment!)*

---

## 8. Quick Tip Before Posting Publicly
- Remember: **Wait until after your FlytBase review** if you want to be extra cautious about confidentiality—Wait: your own project code/portfolio is completely yours, though check the assignment PDF footer (*"Confidential - This document contains proprietary information of FlytBase"*): **DO NOT upload FlytBase's assignment PDF** anywhere publicly, and on LinkedIn simply frame it as **"an autonomous docked-drone security analyst project (SentinelDock)"** without naming FlytBase's confidential brief or quoting the PDF! Good habit to protect yourself professionally.
