# SentinelDock: Drone Security Analyst Agent

**Md Aman Alam**  
amankhan34356@gmail.com · [LinkedIn](https://www.linkedin.com/in/md-aman-alam-a04552289/)  
**Live Prototype:** https://sentineldock-drone-agent.onrender.com/  
**Date:** December 23, 2026  

> **30-second reviewer tour on the live link:** Open the app → scrub to **`F-010`** (*Blue Ford F150, visit #2*) → scrub to **`F-022`** (*midnight loitering at Main Gate*) & click **Thermal** → switch the **Engine** dropdown to **Baseline A: Keyword Rules** to watch false positives spike, then back to **Proposed C** → open **Injection & Upload Lab** and click **Fuel Shed Smoke** to test live re-indexing.

---

## 1. The Problem & Why I Built It This Way

When a docked drone watches a property every day, raw video and telemetry create two bad outcomes for the person who actually owns the site. Either the system misses what happens across time—it logs every clip independently and never realizes the same blue Ford F150 showed up twice—or it sends so many noisy alerts (tree shadows, passing cars on the road outside, the scheduled guard walking his beat) that people stop looking at them and miss a real intrusion at midnight.

So the value to a property owner is pretty straightforward: turn the drone feed into a calm, searchable analyst that remembers earlier sightings, only wakes you up when something actually matters, and gives you a clear action to take right now.

### Feature Spec (Core Requirements)
1. **Context-aware logging:** Pair every frame with drone telemetry (coordinates, altitude, battery, wind, visibility, weather, sensor mode, gate status) and map detections onto named property zones so logs read cleanly (e.g., *"Blue Ford F150 spotted at Garage, 12:00 (visit #2 today)."*).
2. **Stateful alerting & safety rules:** Track entities across the whole mission to catch return visits, dwell-time loitering, tailgating behind an authorized vehicle, multi-person fence breaches, smoke/fire hazards, and drone flight-safety issues (low battery RTD, high wind), while suppressing benign noise with an auditable reason.
3. **Frame-by-frame search & Q&A:** Index every frame so an operator can filter by time window (including overnight wrap-around like `23:50–00:10`), zone, object, or plain English (`"show all truck events"`), get a one-sentence summary of the mission, and ask follow-up questions that cite real frame IDs.

**Explicit non-goals for this prototype:** real MAVLink/RTK drone flight control (alerts recommend actions for a human or downstream API), multi-tenant auth, and training a custom object detector from scratch.

---

## 2. How SentinelDock Is Designed

I avoided wiring every video frame straight into a Vision-Language Model (VLM). At fleet scale, running a VLM on every frame is slow, expensive, and unnecessary when most frames are empty grass or routine daytime movement.

Instead, SentinelDock splits the work into a **fast deterministic reasoning core** and an **optional VLM layer**:

1. **Telemetry & Geofence Resolver (`backend/property_map.py`)** — A 100m × 100m property map divided into 11 priority-ordered zones (`drone_dock`, `fuel_shed`, `main_gate`, `garage`, `loading_dock`, `warehouse_yard`, `west_fence`, `north_fence`, `south_lawn`, `driveway`, and the exterior public `east_road`). Restricted hours wrap correctly past midnight (e.g., `22:00–06:00`), so `00:01` at Main Gate is treated as after-hours.
2. **Perception Adapter (`backend/missions.py`, `backend/vlm_client.py`)** —
   - For the 3 preloaded demo missions (**48 frames total**), perception uses **simulated structured detections** paired with realistic telemetry and rendered visually on an interactive overhead SVG map. I wanted anyone opening the deployed link to experience the full pipeline immediately without hitting rate limits or entering an API key.
   - For real footage, the **Injection & Upload Lab** uses browser-side HTML5 `<canvas>` sampling to pull keyframes from `.mp4/.mov/.webm` clips or image files (so the server doesn't need `ffmpeg`), measuring brightness, frame-diff motion score, and dominant color bands. It labels those frames honestly as `client_heuristic`. If a user enters their own **Gemini API key** in Settings (kept in session memory only, never stored), it switches to real `gemini_vlm` object detection.
3. **Cross-Frame Entity Re-ID & Memory (`backend/reid_memory.py`)** — Each sighting updates an `EntityTrack` store using plate/appearance keys plus a spatial-temporal proximity fallback. If the same entity disappears for `≥600s` (10 minutes) and comes back, it increments `visit_count` and triggers a repeat-visitor event. If it stays inside one zone, continuous `current_dwell_sec` accumulates for loitering detection.
4. **Rule & Suppression Engine (`backend/rules.py`)** — Evaluates security, safety, contextual, and flight-telemetry rules, and supports three selectable modes right in the dashboard header so you can compare them live:
   - **Baseline A (`baseline_keyword`):** naive single-frame object/motion alerting, no telemetry, no memory.
   - **Baseline B (`baseline_geofence`):** adds zones and restricted hours, still no cross-frame memory or suppression.
   - **Proposed C (`context_agent`):** full SentinelDock pipeline with repeat-visit matching, dwell-time loitering, tailgating/multi-actor relational checks, authorized-schedule suppression, confidence gating, and a **hard rule that safety hazards (smoke/fire) are never suppressed**, even in dense fog or low confidence.
5. **Hybrid Frame Index & Grounded Q&A (`backend/index.py`, `backend/qa_agent.py`)** — Every processed frame goes into an in-memory **SQLite FTS5** table (Porter-stemmed BM25 ranking) combined with pure-Python **TF-IDF word + character-3-gram cosine similarity** using **Reciprocal Rank Fusion (`k=40`)**. That gives both exact keyword hits and partial/morphological matching in ~0.5 ms without needing a separate vector database for the prototype. Follow-up Q&A routes questions through the index, entity memory, and alert store and returns clickable frame citations (`[F-010]`, `[F-022]`).

![SentinelDock Command Center live on Render showing midnight loitering frame F-022](report_assets/01_command_center_f022.png)  
*Figure 1 — Command Center (live on Render): Frame `F-022` (00:01) flagging CRITICAL loitering at Main Gate with live telemetry, rule trace, and recommended action.*

---

## 3. Assumptions & Tool Choices

- **Assumptions:** Fixed 100m × 100m site with `DOCK-01` at `(50m, 50m)`; `600s` gap separates distinct visits; loitering thresholds range from `45s` (`fuel_shed`, `west_fence`, `drone_dock`) to `180s` (`loading_dock`, `south_lawn`). Preloaded missions use clean simulated detections to isolate and test the reasoning, memory, and indexing layers.
- **Why FastAPI + Pydantic v2:** Strict schemas for telemetry/detections, async support for optional Gemini calls, fast startup, tiny Docker image.
- **Why SQLite FTS5 + TF-IDF RRF instead of a hosted vector DB:** Zero extra infra, zero cold-start failures on free hosting, and genuinely fast BM25 + fuzzy similarity over structured logs and captions. For production fleets, I'd swap it for Postgres + `pgvector` or Qdrant alongside TimescaleDB/ClickHouse (detailed in `ARCHITECTURE.md` and the live scaling estimator in the app).
- **Why plain ES modules + inline SVG for the frontend:** No fragile build step, razor-sharp overhead map at any zoom level, real-time Auto/Thermal/Fog visual overlays, and fast Render deploys.
- **Why Gemini REST via `httpx`:** Lets the prototype stay lightweight with zero heavy SDK bloat while still supporting real multimodal image analysis when a user supplies a key.

---

## 4. What I Tested & What Actually Happened

I wrote a reproducible benchmark script (`eval/benchmark.py`) and ran all three pipeline modes on the exact same **48 labeled frames** across three missions:
- **24h Perimeter Watch** (26 frames): morning dock launch, *Blue Ford F150* visiting Main Gate at `08:12` and returning to Garage at `12:00`, daytime security guard, tree-shadow noise, exterior East Road car, stray dog, floodlight glare, midnight Main Gate loitering (`00:00–00:06`), and a `16%` low-battery RTD warning.
- **Emergency Response Drill** (12 frames): tailgating through an open gate barrier, coordinated two-person West Fence breach, Fuel Shed smoke escalating to open flame, and `14.8 m/s` high-wind gust advisory.
- **Low-Light & Fog Stress Test** (10 frames): fog/glare noise traps, low-confidence deer silhouette held for temporal check, creeping Black SUV confirmed across consecutive frames, and a thermal-fusion catch of a person hidden behind the Garage.

### 4.1 Ablation Results (from `eval/results.json`)

![Entity Memory tab live on Render showing VEH-001 Blue Ford F150 repeat visit x2](report_assets/02_entity_memory.png)  
*Figure 2 — Entity Memory (live on Render): Tracks `VEH-001` Blue Ford F150 (`REPEAT ×2`: Main Gate `08:12` → Garage `12:00`) and `PER-001` guard patrol. The `0.47ms` readout reflects live Render free-CPU timing with full FTS5 indexing enabled.*

![Experiments & Scale dashboard showing ablation charts, table, and adversarial probes](report_assets/04_experiments_scale.png)  
*Figure 3 — Experiments & Scale tab: Precision/Recall/F1 ablation charts, false-positive reduction, measured comparison table, disclosure note, and adversarial edge-case audit.*

| Variant | Precision | Recall | F1 | FP Frames | FN Frames | Active Alerts | Suppressed | Repeat ID | Latency / Frame |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline A: Keyword Rules | 48.5% | 100.0% | 65.3% | 17 | 0 | 35 | 0 | 0/1 | 0.016 ms |
| Baseline B: Geofence + Time | 79.0% | 93.8% | 85.7% | 4 | 1 | 21 | 0 | 0/1 | 0.012 ms |
| **Proposed C: SentinelDock** | **100.0%** | **100.0%** | **100.0%** | **0** | **0** | **23** | **16** | **1/1** | **0.057 ms** |

Two honest caveats about that table:
1. **Why Proposed C hits 100% F1 here:** The 48 simulated frames were designed alongside the rules, so this proves the *reasoning, geofencing, memory, and suppression logic* behave consistently—it does **not** claim 100% accuracy on messy real-world drone video.
2. **Why Proposed C has 23 alerts vs. Baseline B's 21:** On multi-threat frames (`F-025`, `E-006`, `E-007`, `E-010`), SentinelDock intentionally emits both the primary security/safety alert and the separate telemetry/multi-actor alert (e.g., `SEC-LOITERING` *and* `TEL-LOW-BATTERY` on the same frame). Frame-level false positives still drop cleanly from **17 → 4 → 0**, and total alert volume drops **34.3%** versus Baseline A.

### 4.2 Search Retrieval Benchmark & Bug Caught in Live Check
On `daily_perimeter_24h`, testing 6 realistic queries (`"show all truck events"`, `"Blue Ford F150 garage"`, `"person loitering main gate midnight"`, `"battery low return to dock"`, `"white delivery van loading dock"`, `"security guard north fence"`) achieved **100% Hit@3 (6/6)** at **0.513 ms average query latency**.

During browser testing, I noticed `"show all truck events"` returned `F-017` (an empty night sweep saying *"no intrusions"*) as a weak 6th result because the character 3-gram `"tru"` matched inside `"intrusions"`. Raising the cosine similarity cutoff in `backend/index.py` from `0.04` to `0.10` dropped that noise hit cleanly—leaving only the 5 actual truck frames (`F-011`, `F-004`, `F-005`, `F-006`, `F-010`).

### 4.3 Adversarial Edge-Case Probes (Finding Real Flaws)
I also wrote 4 nasty edge-case probes specifically to try to break the rules:

| Probe | Expected | Observed | Result | What It Taught Me |
|---|---|---|---|---|
| Two different blue Ford F150s with no plate/tag | 2 separate tracks | 1 track (`repeat_alert=True`) | **LIMITATION** | Without visual embeddings (CLIP/OSNet) or LPR plates, fallback matching collides on same color + make/model. |
| Faint smoke (`0.39` conf) near Fuel Shed in fog | Raise safety alert | `safety_alerts=1` | **PASS** | Keeping hazards exempt from confidence gating stops fog filtering from hiding an early fire. |
| Authorized guard at `22:05` (5 min past `22:00` shift) | Flag handover check, never drop silently | `CTX-OFF-SHIFT-AUTH` (LOW) | **PASS (fixed!)** | **Real bug caught:** on the first run this case vanished completely (`0 active, 0 suppressed`). I added `CTX-OFF-SHIFT-AUTH` so off-shift authorized activity always leaves a verification alert. |
| Shadow misclassified as person at `0.52` conf | Ideally wait for 2nd frame | `active_alerts=1 (HIGH)` | **LIMITATION** | Single-frame after-hours person rule fires right above `0.48`. A 2-frame confirmation window would cut borderline FPs at a tiny latency cost. |

### 4.4 Automated Tests & Dynamic Testing
- **18/18 `pytest` tests passing** (`tests/test_pipeline.py`, `tests/test_index_and_qa.py`, `tests/test_api.py`), covering geofence mapping, overnight time wrap-around, Blue Ford F150 repeat logging, midnight loitering, suppression rules, emergency drill scenarios, fog/thermal fusion, search/Q&A citations, live injection + reset, image upload heuristics, and `/api/experiments`.
- **Dynamic scenarios:** Evaluators can open **Injection & Upload Lab** to inject presets (`Midnight Loiterer`, `Repeat Blue Ford F150`, `Fuel Shed Smoke`, `Battery 11% + Wind 13.8 m/s`, `Main Gate Tailgate`, `Tree Shadow Noise`) or custom events and watch the pipeline re-run and re-index immediately.

### 4.5 Sample Outputs
![Grounded Analyst Q&A live on Render with citations and expanded reasoning trace](report_assets/03_analyst_qa.png)  
*Figure 4 — Grounded Analyst Q&A (live on Render): Answers inventory and repeat-visit questions strictly from memory and indexed frames, surfacing both repeat visitors (`VEH-001` and `PER-001`) with clickable frame citations and expandable reasoning trace.*

- **Log:** `Blue Ford F150 spotted at Garage, 12:00 (visit #2 today).`
- **Alert (CRITICAL):** `Person (dark hoodie) loitering at Main Gate, 00:01 (dwell 60s, seen in 2 frames).`  
  *Recommended action:* Activate drone spotlight and audible deterrence warning, verify gate/door lock remotely, and alert on-call security.
- **One-sentence summary (`24h Perimeter Watch`):** *"Across 26 frames (06:15–00:09), SentinelDock monitored 24h Perimeter Watch and flagged a repeat Blue Ford F150 (2 visits across Main Gate and Driveway), midnight/after-hours loitering at Main Gate (00:01), a thermal-confirmed concealed person at Main Gate, and a low-battery RTD warning (00:06), while suppressing 12 benign or low-confidence event(s)."*

---

## 5. How It Scales (10 → 1,000 Docked Drones)

Using explicit assumptions—6 patrol hrs/drone/day, 1 FPS sampling, ~120 KB JPEG frame, 1.5 KB index row, and ~\$0.00015 per VLM-escalated frame (Flash-tier estimate)—selective Tier-1 gating cuts VLM spend dramatically compared to analyzing every frame:

| Fleet Size | Frames / Day | Naive 100% VLM / Day | Dual-Tier (8% Escalation) | 30-Day Hot Storage | Suggested Stack |
|---|---:|---:|---:|---:|---|
| 10 drones | 216K | ~\$32 | ~\$2.59 | ~740 GB | Single FastAPI node + SQLite FTS5 / Postgres |
| 100 drones | 2.16M | ~\$324 | ~\$26 | ~7.4 TB | Redis Streams + Postgres/`pgvector` + TimescaleDB + S3 |
| 1,000 drones | 21.6M | ~\$3,240 | ~\$259 | ~74 TB | Kafka/Redpanda + Edge jetson/dock CV + Qdrant + ClickHouse + S3 lifecycle |

---

## 6. How I Used AI & What Was New to Me

I used **Antigravity (Gemini)** throughout this assignment—not to blindly generate one giant script, but by breaking the problem down from the evaluation rubric first and reviewing what came back at each step:

- **Before prompting:** I read the scoring table closely and saw that *Experimentation & Innovation (30%)* and *Reasoning & Scalability (25%)* mattered more than fancy boilerplate, and that reviewers test the **live deployed app, report, and video**. That pushed me toward a zero-key, instant-loading dual-tier prototype instead of a brittle pipeline that breaks without API credits.
- **How I steered and corrected the output:** I asked for a side-by-side ablation benchmark rather than claiming improvements without numbers, added adversarial edge-case probes specifically to catch silent failures (which caught the `22:05` off-shift guard drop bug), and did a live browser pass across all tabs. That pass caught HUD/label overlaps on the SVG map, tight chart margins, and the `"tru"`/`"intrusions"` search false match—all fixed and re-verified before deployment.
- **What was genuinely new to me:** **Drone telemetry and geofence rule architecture.** Thinking through docked drone states (`docked`, `airborne`, `returning`), battery/wind safety overrides, sensor-mode switches (`rgb` → `low_light` → `thermal_fusion`), exterior road exclusion, and midnight-wrapping restricted zone rules was the most interesting new domain piece for me—and it made the whole agent feel much closer to how a real FlytBase dock operates.

---

## 7. Next Steps

If I kept building SentinelDock past a 2-day sprint, I would tackle these in order:
1. **Real visual Re-ID + LPR:** Pair cropped vehicle/person embeddings (`CLIP` or `OSNet`) with license-plate OCR (`PaddleOCR`) so two identical blue trucks never merge into one track.
2. **2-frame temporal confirmation:** Add hysteresis for borderline `0.48–0.65` non-hazard detections while keeping safety hazards immediate.
3. **Real aerial video benchmark:** Evaluate an end-to-end detector + VLM pipeline on public drone datasets (like VisDrone or Okutama-Action) so vision errors are measured honestly alongside reasoning errors.
4. **Live access-control & shift rosters:** Replace static schedule windows with real badge/delivery manifest APIs.
5. **Persistent fleet backend:** Move from in-memory SQLite to Kafka/Redpanda → TimescaleDB/ClickHouse + `pgvector`/Qdrant with S3 frame retention tiers.
