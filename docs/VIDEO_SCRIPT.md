# Video Walkthrough Script (5–8 Minutes · Own Voiceover)

> **Target Split from Assignment PDF:** **~80% Demo (~5.5 min)** + **~20% Process & Prompts (~1.5 min)**. Total target: **~7 minutes**.
> Record your screen with your own voiceover (Loom, OBS, or macOS QuickTime `Cmd+Shift+5`) and upload as Unlisted YouTube / Google Drive (Anyone with link can view).

---

## Part 1 — Demo (~5:30 min, 80%)

### [0:00 – 0:40] Hook & Live Architecture Overview
- Show the **SentinelDock Command Center** on your deployed link.
- Say: *"Hi, I'm [Your Name], and this is SentinelDock — my Drone Security Analyst Agent prototype for the FlytBase assignment. It takes docked drone telemetry and video frames, builds cross-frame entity memory, raises prioritized security and safety alerts, and indexes every frame for instant search and Q&A."*
- Point briefly to the **one-sentence mission summary banner**, **5 KPI cards**, and the perception-source pill (`Simulated Structured`, noting that uploaded videos also work with optional live Gemini VLM).

### [0:40 – 2:10] Mission 1: `24h Perimeter Watch` (Core Requirements)
- Hit **Play Mission** briefly (or scrub timeline bars) from morning launch (`F-001`) to:
  - **`F-004` / `F-006` (08:12–08:18):** *Blue Ford F150* enters Main Gate and stops at Garage — logged as Visit #1 (authorized morning entry, no panic).
  - **`F-007` (09:30):** *Security Guard* suppressed via shift schedule; **`F-008`:** tree shadow suppressed; **`F-016`:** exterior East Road car ignored outside geofence!
  - **`F-010` (12:00):** **Blue Ford F150 returns to Garage** — cross-frame Re-ID matches `VEH-001`, flags **Visit #2 today**!
  - **`F-021 → F-025` (00:00–00:06):** Switch view to **Thermal**! Unknown person paces at Main Gate → escalates to **CRITICAL Loitering** with actionable recommendation (spotlight, gate lock, alert security), followed by **Low Battery (16%) RTD** safety alert while airborne!
- Click the **Engine dropdown** → flip to **Baseline A: Keyword Rules** → show the amber banner and alert storm (17 alerts instead of 7!) → flip back to **Proposed C: Context Agent**.

### [2:10 – 2:55] Emergency Drill & Low-Light Fog Stress Test
- Switch Mission → **Emergency Response Drill**: quickly scrub to **`E-004` (Tailgating)**, **`E-006` (Multi-actor West Fence breach)**, **`E-009` (Fuel Shed Fire hazard)**, and **`E-010` (High Wind 14.8 m/s)**.
- Switch Mission → **Low-Light & Fog Stress Test**: show fog noise suppression (`W-002`, `W-003`, `W-004`), temporal confirmation of creeping Black SUV (`W-006/007`), and **Thermal Fusion catching a concealed person behind the Garage (`W-008`)**.

### [2:55 – 3:55] Frame Index, Entity Memory & Grounded Q&A
- Open **Frame Index & Search**: click `"show all truck events"` and set a midnight time window (`23:50`–`00:10`) to show sub-ms **SQLite FTS5 BM25 + TF-IDF RRF** scores and clickable jumps.
- Open **Entity Memory**: show the **Blue Ford F150 (`REPEAT ×2`)** card with trajectory `main_gate → driveway → garage` and clickable visit timeline chips.
- Open **Analyst Q&A**: ask `"What objects were in the video?"` and `"Which vehicle entered twice today?"` → expand the **reasoning trace** and click a **frame citation pill** to jump right back to the map!

### [3:55 – 4:40] Dynamic Injection Lab & Optional Video Upload
- Open **Injection & Upload Lab**: click **`Fuel Shed Smoke`** (or **`Midnight Loiterer`**) preset → watch it instantly run the 5-stage pipeline, raise a CRITICAL safety alert, and re-index the mission! Mention the browser-side Canvas `.mp4/.png` video uploader + optional live Gemini API key in Settings.

### [4:40 – 5:30] Experiments, Honest Failure Modes & Fleet Scale
- Open **Experiments & Scale**:
  - Walk through the **ablation charts** (Baseline A `65.3% F1, 17 FP` → Baseline B `85.7% F1, 4 FP` → Proposed C `100% F1, 0 FP` on the synthetic suite, transparently disclosing why).
  - Highlight the **Adversarial Edge-Case Audit** — especially how the `22:05` off-shift guard probe **caught a real silent-drop bug** that you fixed with `CTX-OFF-SHIFT-AUTH`, plus the 2 honest limitations (identical-truck Re-ID collision without embeddings, borderline 0.52 shadow).
  - Drag the **Fleet Scaling Estimator** sliders from `10 → 100 → 1,000` drones showing Tier-1 gating saving ~92% of VLM cost at 8% escalation.

---

## Part 2 — Your Process & AI Usage (~1:30 min, 20%)

### [5:30 – 7:00] Behind the Scenes (IDE + Terminal + Thinking)
- Switch to your **IDE / Terminal** showing the repo layout (`backend/`, `eval/benchmark.py`, `tests/`), and run `pytest -v` live (18 passed in ~0.15s!).
- Explain:
  1. **What you did before prompting:** Read the rubric carefully, noticed *Experimentation & Innovation (30%)* and *Reasoning & Scalability (25%)* carry over half the score, and realized evaluators open the **deployed app + report + video** (not raw code).
  2. **Key prompt/iteration decisions:** Show your initial prompt and explain how you steered the AI toward a **zero-hallucination dual-tier architecture** (deterministic core + SQLite FTS5 hybrid index + optional Gemini VLM), rejected fake hardcoded metrics, and demanded **both** an ablation benchmark and adversarial edge-case probes.
  3. **What you learned & next steps:** SQLite FTS5 + RRF, browser Canvas frame sampling, and next steps (CLIP/OSNet embeddings, LPR OCR, 2-frame hysteresis, public VisDrone/Okutama evaluation).
- Close cleanly with a thank-you!
