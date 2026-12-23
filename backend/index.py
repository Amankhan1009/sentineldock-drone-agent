"""Hybrid Frame-by-Frame Index using SQLite FTS5 (BM25) + TF-IDF Cosine Vector Search.

Combines:
  1. Exact SQL structured filtering (time range, object class, zone, severity, entity ID)
  2. SQLite FTS5 BM25 keyword ranking
  3. Pure-Python TF-IDF word + character-trigram cosine similarity
  4. Reciprocal Rank Fusion (RRF) for unified relevance scoring
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter
from typing import Any

from backend.property_map import clock_to_minutes
from backend.schemas import ProcessedFrame, SearchQuery, SearchResultItem

TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "in", "on", "at", "to", "for",
    "of", "with", "and", "or", "all", "show", "me", "find", "list", "frames",
    "events", "what", "which", "any", "did", "happened", "during", "from", "by",
}


def _tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if len(t) > 1 and t not in STOPWORDS]


def _word_and_char_terms(text: str) -> list[str]:
    words = _tokenize(text)
    terms = list(words)
    # Character 3-grams give typo tolerance and partial match (e.g. "truck" <-> "trucks", "loiter" <-> "loitering")
    for w in words:
        if len(w) >= 4:
            for i in range(len(w) - 2):
                terms.append(f"#{w[i:i+3]}")
    return terms


def _fts_sanitize(query: str) -> str:
    tokens = _tokenize(query)
    if not tokens:
        return ""
    return " OR ".join(f'"{t}"*' for t in tokens)


class HybridFrameIndex:
    """Per-mission in-memory SQLite + FTS5 + TF-IDF hybrid index."""

    def __init__(self, mission_id: str) -> None:
        self.mission_id = mission_id
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()
        self._frames: dict[str, ProcessedFrame] = {}
        self._doc_tf: dict[str, Counter[str]] = {}
        self._df: Counter[str] = Counter()
        self._doc_count = 0

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE frames (
                frame_id TEXT PRIMARY KEY,
                frame_index INTEGER,
                clock_time TEXT,
                clock_min INTEGER,
                epoch_sec INTEGER,
                zone_id TEXT,
                zone_name TEXT,
                max_severity TEXT,
                threat_score REAL,
                object_classes TEXT,
                object_labels TEXT,
                entity_ids TEXT,
                log_entry TEXT,
                enriched_description TEXT,
                tags TEXT,
                search_blob TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE VIRTUAL TABLE frames_fts USING fts5(
                frame_id UNINDEXED,
                search_blob,
                tokenize='porter unicode61'
            )
            """
        )
        self.conn.commit()

    def build(self, frames: list[ProcessedFrame]) -> None:
        """Clear and index all processed frames."""
        cur = self.conn.cursor()
        cur.execute("DELETE FROM frames")
        cur.execute("DELETE FROM frames_fts")
        self._frames.clear()
        self._doc_tf.clear()
        self._df.clear()
        self._doc_count = 0

        for f in frames:
            self.add_frame(f, commit=False)
        self.conn.commit()

    def add_frame(self, f: ProcessedFrame, commit: bool = True) -> None:
        self._frames[f.frame_id] = f
        obj_classes = sorted({d.obj_class.value for d in f.detections})
        obj_labels = [d.label for d in f.detections]
        alert_text = " ".join(f"{a.title} {a.message} {a.rule_id}" for a in f.alerts)
        search_blob = " ".join(
            [
                f.frame_id,
                f.clock_time,
                f.zone_id.replace("_", " "),
                f.zone_name,
                f.max_severity.value,
                f.raw_caption,
                f.enriched_description,
                f.log_entry,
                " ".join(obj_classes),
                " ".join(obj_labels),
                " ".join(d.subtype or "" for d in f.detections),
                " ".join(d.color or "" for d in f.detections),
                " ".join(f.entity_ids),
                " ".join(f.tags),
                alert_text,
            ]
        )

        cur = self.conn.cursor()
        cur.execute(
            """
            INSERT OR REPLACE INTO frames (
                frame_id, frame_index, clock_time, clock_min, epoch_sec,
                zone_id, zone_name, max_severity, threat_score,
                object_classes, object_labels, entity_ids,
                log_entry, enriched_description, tags, search_blob
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f.frame_id,
                f.frame_index,
                f.clock_time,
                clock_to_minutes(f.clock_time),
                f.epoch_sec,
                f.zone_id,
                f.zone_name,
                f.max_severity.value,
                f.threat_score,
                ",".join(obj_classes),
                " | ".join(obj_labels),
                ",".join(f.entity_ids),
                f.log_entry,
                f.enriched_description,
                ",".join(f.tags),
                search_blob,
            ),
        )
        cur.execute("DELETE FROM frames_fts WHERE frame_id = ?", (f.frame_id,))
        cur.execute(
            "INSERT INTO frames_fts (frame_id, search_blob) VALUES (?, ?)",
            (f.frame_id, search_blob),
        )

        # Update TF-IDF index
        if f.frame_id in self._doc_tf:
            for term in self._doc_tf[f.frame_id]:
                self._df[term] -= 1
        else:
            self._doc_count += 1
        tf = Counter(_word_and_char_terms(search_blob))
        self._doc_tf[f.frame_id] = tf
        for term in tf:
            self._df[term] += 1

        if commit:
            self.conn.commit()

    def _cosine_scores(self, query: str, candidate_ids: set[str]) -> dict[str, float]:
        q_terms = _word_and_char_terms(query)
        if not q_terms or not self._doc_count:
            return {}
        q_tf = Counter(q_terms)
        n = self._doc_count

        def idf(t: str) -> float:
            return math.log((n + 1) / (self._df.get(t, 0) + 1)) + 1.0

        q_vec = {t: (1 + math.log(c)) * idf(t) for t, c in q_tf.items()}
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

        scores: dict[str, float] = {}
        for fid in candidate_ids:
            tf = self._doc_tf.get(fid)
            if not tf:
                continue
            dot = 0.0
            d_norm_sq = 0.0
            for t, c in tf.items():
                w = (1 + math.log(c)) * idf(t)
                d_norm_sq += w * w
                if t in q_vec:
                    dot += w * q_vec[t]
            if dot > 0:
                scores[fid] = dot / (math.sqrt(d_norm_sq) * q_norm)
        return scores

    def _matches_time_window(self, clock_min: int, start_min: int | None, end_min: int | None) -> bool:
        if start_min is None and end_min is None:
            return True
        if start_min is not None and end_min is not None:
            if start_min <= end_min:
                return start_min <= clock_min <= end_min
            # Overnight wrap window, e.g. 22:00 to 02:00
            return clock_min >= start_min or clock_min <= end_min
        if start_min is not None:
            return clock_min >= start_min
        return clock_min <= (end_min if end_min is not None else 1440)

    def search(self, req: SearchQuery) -> list[SearchResultItem]:
        clauses: list[str] = []
        params: list[Any] = []

        if req.object_class:
            clauses.append("(LOWER(object_classes) LIKE ? OR LOWER(object_labels) LIKE ?)")
            like = f"%{req.object_class.lower()}%"
            params.extend([like, like])
        if req.zone_id:
            clauses.append("zone_id = ?")
            params.append(req.zone_id)
        if req.severity:
            clauses.append("max_severity = ?")
            params.append(req.severity.upper())
        if req.entity_id:
            clauses.append("UPPER(entity_ids) LIKE ?")
            params.append(f"%{req.entity_id.upper()}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.conn.execute(f"SELECT * FROM frames {where_sql} ORDER BY frame_index ASC", params).fetchall()

        start_min = clock_to_minutes(req.start_time) if req.start_time else None
        end_min = clock_to_minutes(req.end_time) if req.end_time else None

        filtered_rows = [r for r in rows if self._matches_time_window(r["clock_min"], start_min, end_min)]
        candidate_ids = {r["frame_id"] for r in filtered_rows}
        if not candidate_ids:
            return []

        q_text = req.query.strip()
        row_map = {r["frame_id"]: r for r in filtered_rows}

        if not q_text:
            items: list[SearchResultItem] = []
            for r in filtered_rows[: req.limit]:
                f = self._frames[r["frame_id"]]
                reasons = ["Structured filter match"] if (req.object_class or req.zone_id or req.severity or req.start_time or req.end_time or req.entity_id) else ["Chronological listing"]
                items.append(
                    SearchResultItem(
                        frame_id=f.frame_id,
                        frame_index=f.frame_index,
                        clock_time=f.clock_time,
                        zone_name=f.zone_name,
                        log_entry=f.log_entry,
                        enriched_description=f.enriched_description,
                        max_severity=f.max_severity,
                        threat_score=f.threat_score,
                        entity_ids=f.entity_ids,
                        object_labels=[d.label for d in f.detections],
                        score=round(f.threat_score / 100.0, 3),
                        match_reasons=reasons,
                    )
                )
            return items

        # 1. FTS5 BM25 ranking
        fts_ranks: dict[str, int] = {}
        fts_q = _fts_sanitize(q_text)
        if fts_q:
            fts_rows = self.conn.execute(
                "SELECT frame_id, bm25(frames_fts) AS rank_score FROM frames_fts WHERE frames_fts MATCH ? ORDER BY rank_score ASC",
                (fts_q,),
            ).fetchall()
            r_idx = 0
            for fr in fts_rows:
                if fr["frame_id"] in candidate_ids:
                    r_idx += 1
                    fts_ranks[fr["frame_id"]] = r_idx

        # 2. TF-IDF + char-trigram cosine vector ranking
        cos_scores = self._cosine_scores(q_text, candidate_ids)
        cos_sorted = sorted(cos_scores.items(), key=lambda kv: -kv[1])
        vec_ranks = {fid: idx + 1 for idx, (fid, score) in enumerate(cos_sorted) if score >= 0.10}

        # 3. Reciprocal Rank Fusion (RRF, k=60)
        matched_ids = set(fts_ranks.keys()) | set(vec_ranks.keys())
        fused: list[tuple[str, float, list[str]]] = []
        for fid in matched_ids:
            rrf = 0.0
            reasons: list[str] = []
            if fid in fts_ranks:
                rrf += 1.0 / (40.0 + fts_ranks[fid])
                reasons.append(f"FTS5 BM25 #{fts_ranks[fid]}")
            if fid in vec_ranks:
                rrf += 1.0 / (40.0 + vec_ranks[fid])
                reasons.append(f"Semantic TF-IDF {cos_scores[fid]:.2f}")
            fused.append((fid, rrf, reasons))

        fused.sort(key=lambda item: (-item[1], row_map[item[0]]["frame_index"]))

        results: list[SearchResultItem] = []
        max_rrf = max((item[1] for item in fused), default=1.0) or 1.0
        for fid, rrf, reasons in fused[: req.limit]:
            f = self._frames[fid]
            results.append(
                SearchResultItem(
                    frame_id=f.frame_id,
                    frame_index=f.frame_index,
                    clock_time=f.clock_time,
                    zone_name=f.zone_name,
                    log_entry=f.log_entry,
                    enriched_description=f.enriched_description,
                    max_severity=f.max_severity,
                    threat_score=f.threat_score,
                    entity_ids=f.entity_ids,
                    object_labels=[d.label for d in f.detections],
                    score=round(rrf / max_rrf, 3),
                    match_reasons=reasons,
                )
            )
        return results

    def stats(self) -> dict[str, Any]:
        count = self.conn.execute("SELECT COUNT(*) FROM frames").fetchone()[0]
        return {
            "engine": "SQLite FTS5 (BM25) + TF-IDF/Char-3gram Cosine + RRF",
            "indexed_frames": count,
            "vocabulary_terms": len(self._df),
        }
