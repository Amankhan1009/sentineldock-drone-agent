"""Optional live Gemini API integration (Vision + Grounded Q&A synthesis).

Activated ONLY when an API key is provided via the GEMINI_API_KEY env var or the
X-Gemini-Api-Key request header. Never stores keys; falls back cleanly on any failure.
"""

from __future__ import annotations

import os
from typing import Any, Optional

import httpx

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-2.0-flash"


def resolve_api_key(header_key: Optional[str] = None) -> Optional[str]:
    key = (header_key or os.environ.get("GEMINI_API_KEY") or "").strip()
    return key if len(key) >= 12 else None


async def analyze_image_with_gemini(
    image_data_url: str,
    zone_name: str,
    clock_time: str,
    api_key: str,
    model: str = DEFAULT_MODEL,
) -> Optional[dict[str, Any]]:
    """Call Gemini Vision on a data URL image and return structured detections + caption."""
    if "," not in image_data_url:
        return None
    header, b64 = image_data_url.split(",", 1)
    mime = "image/jpeg"
    if "png" in header:
        mime = "image/png"
    elif "webp" in header:
        mime = "image/webp"

    prompt = (
        f"You are a drone security analyst monitoring zone '{zone_name}' at time {clock_time}. "
        "Describe what you see in ONE concise sentence, and list any visible security-relevant objects "
        "(people, vehicles, animals, smoke/fire hazards). Reply strictly as JSON with keys: "
        '{"caption": string, "objects": [{"obj_class": "person|vehicle|animal|hazard|noise", '
        '"label": string, "color": string, "subtype": string, "confidence": 0.0-1.0, '
        '"motion_state": "stationary|moving|pacing|entering|exiting|expanding|passing"}]}'
    )

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime, "data": b64}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }

    url = f"{GEMINI_BASE}/{model}:generateContent?key={api_key}"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            import json

            parsed = json.loads(text)
            if isinstance(parsed, dict) and "caption" in parsed:
                return parsed
            return None
    except Exception:
        return None


async def synthesize_qa_with_gemini(
    question: str,
    context_summary: str,
    api_key: str,
    model: str = DEFAULT_MODEL,
) -> Optional[str]:
    """Use Gemini to polish a grounded answer STRICTLY from retrieved frame evidence."""
    prompt = (
        "You are SentinelDock, a drone security analyst. Answer the user's question concisely "
        "(2–4 sentences max) using ONLY the verified frame evidence below. Cite frame IDs like [F-010] "
        "and timestamps. Never invent objects or times not present in the evidence.\n\n"
        f"EVIDENCE:\n{context_summary}\n\n"
        f"QUESTION: {question}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.15, "maxOutputTokens": 260},
    }
    url = f"{GEMINI_BASE}/{model}:generateContent?key={api_key}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None
