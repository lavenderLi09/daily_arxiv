from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List

from .models import Paper, ScoredPaper


def save_raw_papers(path: Path, papers: Iterable[Paper]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for p in papers:
            f.write(json.dumps(_paper_to_dict(p), ensure_ascii=False) + "\n")


def save_scored_papers(path: Path, papers: Iterable[ScoredPaper]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for s in papers:
            f.write(json.dumps(_scored_to_dict(s), ensure_ascii=False) + "\n")


def load_feedback_records(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    out: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            out.append(json.loads(line))
    return out


def build_feedback_memory(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    pos_terms: Dict[str, int] = {}
    neg_terms: Dict[str, int] = {}
    positive_authors: Dict[str, int] = {}

    for r in records:
        rel = r.get("relevance")
        quality = r.get("quality")
        follow = r.get("follow_action")
        text = (r.get("title", "") + " " + r.get("abstract_en", "")).lower()
        terms = _extract_terms(text)
        authors = r.get("authors", [])

        is_strong_pos = rel == "契合" and quality == "高质量" and follow == "持续关注"
        is_neg = quality == "低质量" and follow == "不持续关注"

        if is_strong_pos:
            for t in terms:
                pos_terms[t] = pos_terms.get(t, 0) + 1
            for a in authors:
                k = a.lower()
                positive_authors[k] = positive_authors.get(k, 0) + 1

        if is_neg:
            for t in terms:
                neg_terms[t] = neg_terms.get(t, 0) + 1

    return {
        "positive_terms": [k for k, _ in sorted(pos_terms.items(), key=lambda x: -x[1])[:120]],
        "negative_terms": [k for k, _ in sorted(neg_terms.items(), key=lambda x: -x[1])[:120]],
        "positive_authors": [k for k, _ in sorted(positive_authors.items(), key=lambda x: -x[1])[:80]],
    }


def load_last_state(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_last_state(path: Path, state: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _paper_to_dict(p: Paper) -> Dict[str, Any]:
    return {
        "arxiv_id": p.arxiv_id,
        "title": p.title,
        "authors": p.authors,
        "abstract_en": p.summary_en,
        "categories": p.categories,
        "primary_category": p.primary_category,
        "published": p.published.isoformat(),
        "updated": p.updated.isoformat(),
        "url": p.url,
        "affiliations": p.affiliations,
    }


def _scored_to_dict(s: ScoredPaper) -> Dict[str, Any]:
    d = _paper_to_dict(s.paper)
    d.update(
        {
            "interest_score": s.interest_score,
            "reason_1line": s.reason_1line,
            "summary_zh_3sent": s.summary_zh_3sent,
            "topic_score": s.topic_score,
            "method_score": s.method_score,
            "history_score": s.history_score,
            "feedback_score": s.feedback_score,
            "is_cross_list_to_sr": (
                s.paper.primary_category != "astro-ph.SR" and "astro-ph.SR" in s.paper.categories
            ),
        }
    )
    return d


def _extract_terms(text: str) -> List[str]:
    banned = {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "using",
        "into",
        "between",
        "their",
        "have",
        "been",
        "which",
    }
    terms = []
    for w in text.replace("/", " ").replace("-", " ").split():
        token = "".join(ch for ch in w if ch.isalnum())
        if len(token) < 4:
            continue
        token = token.lower()
        if token in banned:
            continue
        terms.append(token)
    return terms
