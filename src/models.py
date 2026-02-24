from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List


@dataclass
class Paper:
    arxiv_id: str
    title: str
    authors: List[str]
    summary_en: str
    categories: List[str]
    primary_category: str
    published: datetime
    updated: datetime
    url: str
    affiliations: List[str] = field(default_factory=list)


@dataclass
class ScoredPaper:
    paper: Paper
    interest_score: float
    reason_1line: str
    summary_zh_3sent: str
    topic_score: float
    method_score: float
    history_score: float
    feedback_score: float
    list_date: str | None = None
