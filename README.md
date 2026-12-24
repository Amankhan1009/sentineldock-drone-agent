# SentinelDock — Drone Security Analyst Agent

**Live Demo:** https://sentineldock-drone-agent.onrender.com/  
**Technical Report:** [PDF](docs/SentinelDock_Report.pdf) · [Markdown](docs/REPORT.md)  
**Author:** Md Aman Alam · [LinkedIn](https://www.linkedin.com/in/md-aman-alam-a04552289/) · `amankhan34356@gmail.com`

A working prototype of an autonomous docked-drone security & safety analyst built for the **FlytBase Hiring Assignment: Agentic AI Engineer**.

![SentinelDock Command Center live on Render](docs/report_assets/01_command_center_f022.png)

## 30-Second Reviewer Tour
1. Scrub to **`F-010`** (*Blue Ford F150 spotted at Garage, 12:00 — visit #2 today*).
2. Scrub to **`F-022`** (*CRITICAL Person loitering at Main Gate, 00:01*) and toggle **Thermal**.
3. Switch **Engine** in the top bar from **Proposed C** to **Baseline A: Keyword Rules** to watch false positives spike (`17 FP → 0 FP` across the 48-frame suite).
4. Check **Frame Index & Search** (`"show all truck events"`), **Entity Memory** (`VEH-001 REPEAT ×2`), and **Analyst Q&A** (clickable frame citations).
5. Try **Injection & Upload Lab** → click **Fuel Shed Smoke** (or upload a real `.mp4`/image clip).

## Key Capabilities
- **Dual-Tier Telemetry + Video Pipeline:** Synchronizes drone telemetry (position, altitude, heading, battery, wind, weather, visibility, sensor mode, gate state) with visual detections across 11 geofenced property zones.
- **Cross-Frame Entity Re-ID & Episodic Memory:** Tracks recurring vehicles and people across a mission timeline (e.g., detects a *Blue Ford F150 returning for visit #2 at Garage, 12:00* after entering *Main Gate, 08:12*) and accumulates continuous dwell time for loitering detection.
- **Context-Aware Alerting & False-Positive Suppression:** Distinguishes real threats (midnight loitering, tailgating, multi-actor fence breach, Fuel Shed smoke/fire, thermal-confirmed intruders, low-battery RTD, high-wind gusts) from authorized guard patrols, scheduled deliveries, exterior road traffic, animals, and fog/glare noise.
- **Hybrid Frame-by-Frame Index:** In-memory **SQLite FTS5 (BM25)** + pure-Python **TF-IDF & character-trigram cosine vector search**, fused with **Reciprocal Rank Fusion (RRF)** and structured filters (time window including midnight wrap-around, object class, zone, severity).
- **Grounded Follow-Up Q&A & One-Sentence Summary:** Answers natural-language questions strictly from indexed frames, memory, and alerts, with clickable frame citations and expandable reasoning traces.
- **Interactive Dashboard + Live Injection + Real Video Upload:** Includes a tactical SVG aerial map (Auto/Thermal modes, FOV cone, trajectory, bounding boxes), threat-score timeline scrubber, live ablation toggle (`Proposed C` vs `Baseline B` vs `Baseline A`), dynamic emergency injection presets, client-side Canvas video/image keyframe extraction, optional live **Gemini VLM** key support, verified ablation charts, adversarial failure-mode probes, and a fleet scaling estimator.

## Quickstart
```bash
pip install -r requirements.txt
python3 -m eval.benchmark          # generates eval/results.json
uvicorn backend.app:app --reload   # open http://127.0.0.1:8000
```

## Run Tests
```bash
pytest -v
```

## Documentation
- [Technical Report (PDF)](docs/SentinelDock_Report.pdf) · [Markdown](docs/REPORT.md)
- [Feature Spec](docs/FEATURE_SPEC.md)
- [Architecture & Scaling](docs/ARCHITECTURE.md)
- [Deployment Guide](docs/DEPLOY_GUIDE.md) (Render / Hugging Face Spaces / Docker)
