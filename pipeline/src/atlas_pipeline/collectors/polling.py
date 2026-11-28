"""Loader and score normalizer for verified public opinion polling registry."""

from __future__ import annotations

import json
import logging
from typing import Any

from ..config import SEED_DIR

logger = logging.getLogger(__name__)


def compute_poll_score(support_pct: float, oppose_pct: float) -> float:
    """Convert support/oppose percentages to a 0..100 reception score (50 = split evenly)."""
    net = support_pct - oppose_pct  # -100..+100
    score = 50.0 + 0.5 * net
    return round(max(0.0, min(100.0, score)), 2)


def load_polls() -> list[dict[str, Any]]:
    path = SEED_DIR / "polls.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["poll_score"] = compute_poll_score(float(row["support_pct"]), float(row["oppose_pct"]))
        out.append(item)
    logger.info("Loaded %d verified public opinion polls", len(out))
    return out
