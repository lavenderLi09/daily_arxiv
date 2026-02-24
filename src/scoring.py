from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from .models import Paper


def score_paper(paper: Paper, profile: Dict[str, Any], feedback_memory: Dict[str, Any]) -> Tuple[float, Dict[str, float], str]:
    scoring = profile.get("scoring", {})
    weights = scoring.get("weights", {})

    topic_score = keyword_match_score(
        paper.title + " " + paper.summary_en,
        scoring.get("topic_keywords", []),
    )
    method_score = keyword_match_score(
        paper.title + " " + paper.summary_en,
        scoring.get("method_keywords", []),
    )
    history_score = author_affiliation_score(
        paper.authors,
        paper.affiliations,
        scoring.get("tracked_authors", []),
        scoring.get("tracked_affiliations", []),
        feedback_memory,
    )
    feedback_score = feedback_similarity_score(paper, feedback_memory)

    total = 100.0 * (
        weights.get("topic_match", 0.35) * topic_score
        + weights.get("method_match", 0.25) * method_score
        + weights.get("author_affiliation_history", 0.20) * history_score
        + weights.get("feedback_similarity", 0.20) * feedback_score
    )
    total = max(0.0, min(100.0, total))

    reason = build_reason(topic_score, method_score, history_score, feedback_score)
    return round(total, 2), {
        "topic": round(topic_score, 4),
        "method": round(method_score, 4),
        "history": round(history_score, 4),
        "feedback": round(feedback_score, 4),
    }, reason


def keyword_match_score(text: str, keywords: Iterable[str]) -> float:
    tokens = text.lower()
    kws = [k.strip().lower() for k in keywords if k.strip()]
    if not kws:
        return 0.0
    hit = sum(1 for k in kws if k in tokens)
    return min(1.0, hit / max(3, len(kws) * 0.5))


def author_affiliation_score(
    authors: List[str],
    affiliations: List[str],
    tracked_authors: List[str],
    tracked_affiliations: List[str],
    feedback_memory: Dict[str, Any],
) -> float:
    a = {x.lower() for x in authors}
    aff = {x.lower() for x in affiliations}
    ta = {x.lower() for x in tracked_authors}
    taff = {x.lower() for x in tracked_affiliations}

    score = 0.0
    if a & ta:
        score += 0.6
    if aff & taff:
        score += 0.4

    positive_authors = {x.lower() for x in feedback_memory.get("positive_authors", [])}
    if a & positive_authors:
        score += 0.3

    return min(1.0, score)


def feedback_similarity_score(paper: Paper, feedback_memory: Dict[str, Any]) -> float:
    # Lightweight proxy: compare keyword overlap with learned positive/negative terms.
    text = (paper.title + " " + paper.summary_en).lower()
    pos_terms = feedback_memory.get("positive_terms", [])
    neg_terms = feedback_memory.get("negative_terms", [])

    pos_hits = sum(1 for t in pos_terms if t and t in text)
    neg_hits = sum(1 for t in neg_terms if t and t in text)

    raw = (pos_hits + 1) / (pos_hits + neg_hits + 2)
    return max(0.0, min(1.0, raw))


def build_reason(topic: float, method: float, history: float, feedback: float) -> str:
    parts = []
    if topic >= 0.5:
        parts.append("主题高度契合")
    if method >= 0.5:
        parts.append("方法路线相关")
    if history >= 0.5:
        parts.append("作者/机构命中历史偏好")
    if feedback >= 0.55:
        parts.append("与历史高质量反馈相似")
    if not parts:
        return "基础匹配一般，建议快速浏览摘要再决定是否深入。"
    return "；".join(parts) + "。"
