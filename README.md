# SentinelDock — Drone Security Analyst Agent

A working prototype of an autonomous docked-drone security & safety analyst built for the **FlytBase Hiring Assignment: Agentic AI Engineer**.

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
- [Feature Spec](docs/FEATURE_SPEC.md)
- [Architecture & Scaling](docs/ARCHITECTURE.md)
- [Submission Report](docs/REPORT.md) (ready to export to PDF / Google Doc)
- [Video Walkthrough Script](docs/VIDEO_SCRIPT.md) (5–8 min, 80% demo / 20% process)
- [Deployment Guide](docs/DEPLOY_GUIDE.md) (Render / Hugging Face Spaces / Docker)
