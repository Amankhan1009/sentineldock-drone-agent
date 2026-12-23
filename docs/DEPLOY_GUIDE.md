# Deployment Guide — Live Public URL (Zero Cost)

You need **one live deployed link** viewable by anyone with the link. Both options below deploy directly from a GitHub repo using the included `Dockerfile` or `render.yaml` with **zero required API keys**.

---

## Option A — Render (Recommended, ~3 minutes)
1. Push this project folder to a new GitHub repository:
   ```bash
   git init
   git add .
   git commit -m "Initial commit: SentinelDock Drone Security Analyst Agent"
   git branch -M main
   git remote add origin https://github.com/<your-username>/sentineldock.git
   git push -u origin main
   ```
2. Go to [render.com](https://render.com) → **New +** → **Blueprint** (or **Web Service**).
3. Connect your GitHub repo. Render automatically detects `render.yaml`:
   - **Build Command:** `pip install -r requirements.txt && python -m eval.benchmark`
   - **Start Command:** `uvicorn backend.app:app --host 0.0.0.0 --port $PORT`
   - **Health Check:** `/api/health`
4. Click **Deploy**. Wait ~2 minutes for the green `Live` badge.
5. Open your public `https://<app-name>.onrender.com` URL and verify all 6 tabs load cleanly.

> **Tip:** Free Render instances sleep after 15 min of inactivity (~30s wake-up). Open the link once right before submitting (or use a free uptime ping) so reviewers get an instant load.

---

## Option B — Hugging Face Spaces (Docker, Always-Friendly Free Tier)
1. Create a new Space on [huggingface.co/new-space](https://huggingface.co/new-space) → choose **Docker** SDK (Blank).
2. Add a quick `PORT=7860` note or update `EXPOSE 7860` / env var `PORT=7860` in Space Settings (`Settings → Variables and secrets → New variable: PORT = 7860`).
3. Push this repo to the Space git remote (or upload files via web UI).
4. Once built, share `https://<username>-<space-name>.hf.space`.

---

## Final 3-Link Submission Checklist
- [ ] **Deployed link** (live app, opens cleanly in incognito, no login required)
- [ ] **Report link** (export `docs/REPORT.md` → PDF or Google Doc, set Drive sharing to *Anyone with the link can view*)
- [ ] **Video walkthrough link** (5–8 min, **your own voiceover**, ~80% demo / ~20% process, Unlisted YouTube / Drive / Loom set to *Anyone with the link can view*)
