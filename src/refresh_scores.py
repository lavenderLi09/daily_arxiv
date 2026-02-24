from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .config import load_env_file, load_profile
from .models import Paper
from .notion_sync import NotionClient
from .scoring import score_paper
from .storage import build_feedback_memory


def _label_adjustment(relevance: str, open_now: str, quality: str, follow_action: str) -> float:
    delta = 0.0
    # Phase 1: pre-read quick triage
    if relevance == "契合":
        delta += 12
    elif relevance == "不契合":
        delta -= 10

    if open_now == "现在点开":
        delta += 10
    elif open_now == "稍后":
        delta += 3
    elif open_now == "跳过":
        delta -= 8

    # Phase 2: post-read quality assessment (optional)
    if quality == "高质量":
        delta += 8
    elif quality == "低质量":
        delta -= 10

    if follow_action == "持续关注":
        delta += 8
    elif follow_action == "仅提醒类似":
        delta += 2
    elif follow_action == "不持续关注":
        delta -= 8

    return delta


def run_refresh(project_root: Path) -> None:
    load_env_file(project_root / ".env")
    profile = load_profile(project_root / "config/user_profile.yaml")

    client = NotionClient.from_env()
    if client is None:
        raise RuntimeError("Missing NOTION_TOKEN / NOTION_DATABASE_ID")

    rows = client.fetch_scoring_rows()
    labeled = [
        r
        for r in rows
        if r.get("relevance") and r.get("quality") and r.get("follow_action")
    ]
    feedback_memory = build_feedback_memory(labeled)

    updated_n = 0
    now = datetime.now(timezone.utc)
    for r in rows:
        page_id = r.get("page_id", "")
        if not page_id:
            continue

        paper = Paper(
            arxiv_id=(r.get("arxiv_id") or "unknown"),
            title=(r.get("title") or ""),
            authors=r.get("authors", []),
            summary_en=(r.get("abstract_en") or ""),
            categories=[],
            primary_category=(r.get("primary_category") or ""),
            published=now,
            updated=now,
            url="",
            affiliations=r.get("affiliations", []),
        )

        base_score, _, reason = score_paper(paper, profile, feedback_memory)
        delta = _label_adjustment(
            r.get("relevance", ""),
            r.get("open_now", ""),
            r.get("quality", ""),
            r.get("follow_action", ""),
        )
        final = max(0.0, min(100.0, round(base_score + delta, 2)))

        # If labels exist, reflect it in the reason briefly.
        if r.get("relevance") or r.get("open_now") or r.get("quality") or r.get("follow_action"):
            reason = f"{reason} 反馈修正已应用。"

        client.update_score_fields(page_id, final, reason)
        updated_n += 1

    print(f"Refreshed interest scores for {updated_n} rows (labeled rows: {len(labeled)}).")


if __name__ == "__main__":
    run_refresh(Path(__file__).resolve().parents[1])
