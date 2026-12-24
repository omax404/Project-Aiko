"""Unified SQLite WAL + FTS5 memory repository with hybrid BM25/recency/importance recall."""

from __future__ import annotations

import math
import re
import time
import uuid
from typing import Any, Literal

from aiko_hub.contracts.api import MemoryRecord
from aiko_hub.persistence.database import Database

MemoryCategory = Literal["fact", "preference", "episode", "instruction"]

_WHITESPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,}")
_FACT_PATTERNS: tuple[tuple[re.Pattern[str], MemoryCategory, float], ...] = (
    (re.compile(r"(?i)\b(?:my name is|call me)\s+([A-Za-z0-9_\- ]{2,40})"), "fact", 0.92),
    (
        re.compile(r"(?i)\bi (?:really\s+)?(prefer|love|like|enjoy|hate|dislike)\s+([^.!?\n]{3,120})"),
        "preference",
        0.82,
    ),
    (re.compile(r"(?i)\bmy favorite\s+([^.!?\n]{3,120})"), "preference", 0.85),
    (
        re.compile(r"(?i)\bi(?:'m|\s+am)?\s+(?:live|living|work|working|study|studying|building)\s+(?:in|at|as|on)\s+([^.!?\n]{2,100})"),
        "fact",
        0.80,
    ),
    (re.compile(r"(?i)\b(?:remember that|don't forget|always)\s+([^.!?\n]{4,180})"), "instruction", 0.92),
)


class MemoryAccessError(PermissionError):
    """Raised when a caller attempts to mutate another subject's memory."""


def _normalize_content(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text.strip().lower())


def _row_to_memory(row: Any) -> MemoryRecord:
    return MemoryRecord(
        id=str(row["id"]),
        owner_sub=str(row["owner_sub"]),
        content=str(row["content"]),
        category=row["category"],
        importance=float(row["importance"]),
        created_at=float(row["created_at"]),
        updated_at=float(row["updated_at"]),
    )


def extract_candidate_facts(user_text: str) -> list[tuple[str, MemoryCategory, float]]:
    """Extract lightweight, high-signal user facts/preferences from a turn."""
    extracted: list[tuple[str, MemoryCategory, float]] = []
    seen: set[str] = set()
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", user_text.strip()):
        cleaned = sentence.strip()
        if len(cleaned) < 8 or len(cleaned) > 300:
            continue
        for pattern, category, importance in _FACT_PATTERNS:
            if pattern.search(cleaned):
                norm = _normalize_content(cleaned)
                if norm not in seen:
                    seen.add(norm)
                    extracted.append((cleaned, category, importance))
                break
    return extracted[:5]


class MemoryStore:
    """Single owner-scoped transactional memory engine backed by SQLite FTS5."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def remember(
        self,
        *,
        owner_sub: str,
        content: str,
        category: MemoryCategory = "fact",
        importance: float = 0.5,
    ) -> MemoryRecord:
        """Store or update a deduplicated memory and keep its FTS5 index synchronized."""
        cleaned = content.strip()
        if not cleaned:
            raise ValueError("Memory content cannot be empty")
        norm = _normalize_content(cleaned)
        clamped_imp = max(0.0, min(1.0, float(importance)))
        now = time.time()

        async with self._db.write_transaction() as conn:
            cur = await conn.execute(
                "SELECT * FROM memories WHERE owner_sub = ? AND normalized_content = ?",
                (owner_sub, norm),
            )
            existing = await cur.fetchone()
            if existing is not None:
                mem_id = str(existing["id"])
                next_imp = max(float(existing["importance"]), clamped_imp)
                await conn.execute(
                    """
                    UPDATE memories
                    SET content = ?, category = ?, importance = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (cleaned, category, next_imp, now, mem_id),
                )
                await conn.execute("DELETE FROM memories_fts WHERE memory_id = ?", (mem_id,))
                await conn.execute(
                    "INSERT INTO memories_fts (memory_id, owner_sub, content) VALUES (?, ?, ?)",
                    (mem_id, owner_sub, cleaned),
                )
                return MemoryRecord(
                    id=mem_id,
                    owner_sub=owner_sub,
                    content=cleaned,
                    category=category,
                    importance=next_imp,
                    created_at=float(existing["created_at"]),
                    updated_at=now,
                )

            mem_id = uuid.uuid4().hex
            await conn.execute(
                """
                INSERT INTO memories (
                    id, owner_sub, content, normalized_content, category, importance,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (mem_id, owner_sub, cleaned, norm, category, clamped_imp, now, now),
            )
            await conn.execute(
                "INSERT INTO memories_fts (memory_id, owner_sub, content) VALUES (?, ?, ?)",
                (mem_id, owner_sub, cleaned),
            )
        return MemoryRecord(
            id=mem_id,
            owner_sub=owner_sub,
            content=cleaned,
            category=category,
            importance=clamped_imp,
            created_at=now,
            updated_at=now,
        )

    async def recall(
        self,
        owner_sub: str,
        query: str,
        *,
        limit: int = 5,
    ) -> list[MemoryRecord]:
        """Rank owner memories using FTS5 BM25 relevance combined with importance & recency."""
        capped = max(1, min(limit, 50))
        tokens = _TOKEN_RE.findall(query.lower())
        conn = self._db.require_conn()
        if not tokens:
            return await self.list_by_owner(owner_sub, limit=capped)

        fts_query = " OR ".join(f'"{tok}"' for tok in dict.fromkeys(tokens[:12]))
        cursor = await conn.execute(
            """
            SELECT m.*, bm25(memories_fts) AS bm25_score
            FROM memories_fts f
            JOIN memories m ON m.id = f.memory_id
            WHERE f.owner_sub = ? AND memories_fts MATCH ?
            LIMIT ?
            """,
            (owner_sub, fts_query, capped * 4),
        )
        rows = await cursor.fetchall()
        if not rows:
            return await self.list_by_owner(owner_sub, limit=capped)

        now = time.time()
        scored: list[tuple[float, MemoryRecord]] = []
        for row in rows:
            rec = _row_to_memory(row)
            # SQLite bm25() returns negative values where more negative == better match
            relevance = 1.0 / (1.0 + math.exp(float(row["bm25_score"])))
            age_days = max(0.0, (now - rec.updated_at) / 86400.0)
            recency = math.exp(-0.03 * age_days)
            combined = 0.55 * relevance + 0.30 * rec.importance + 0.15 * recency
            scored.append((combined, rec))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [rec for _score, rec in scored[:capped]]

    async def list_by_owner(self, owner_sub: str, *, limit: int = 50) -> list[MemoryRecord]:
        """List owned memories sorted by importance and recency."""
        capped = max(1, min(limit, 200))
        conn = self._db.require_conn()
        cursor = await conn.execute(
            """
            SELECT * FROM memories
            WHERE owner_sub = ?
            ORDER BY importance DESC, updated_at DESC
            LIMIT ?
            """,
            (owner_sub, capped),
        )
        rows = await cursor.fetchall()
        return [_row_to_memory(row) for row in rows]

    async def delete(self, owner_sub: str, memory_id: str) -> bool:
        """Delete an owned memory and purge its FTS5 index row."""
        async with self._db.write_transaction() as conn:
            cur = await conn.execute("SELECT owner_sub FROM memories WHERE id = ?", (memory_id,))
            row = await cur.fetchone()
            if row is None:
                return False
            if str(row["owner_sub"]) != owner_sub:
                raise MemoryAccessError("Memory belongs to another subject")
            await conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            await conn.execute("DELETE FROM memories_fts WHERE memory_id = ?", (memory_id,))
        return True
