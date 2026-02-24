from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from .arxiv_client import fetch_new_list_ids_with_date, fetch_papers_by_ids, fetch_recent_sr
from .config import load_env_file, load_profile
from .models import ScoredPaper
from .notion_sync import NotionClient
from .scoring import score_paper
from .storage import (
    build_feedback_memory,
    load_feedback_records,
    load_last_state,
    save_last_state,
    save_raw_papers,
    save_scored_papers,
)
from .summary import generate_zh_summary_3sent


def run_daily(project_root: Path) -> None:
    load_env_file(project_root / ".env")
    profile = load_profile(project_root / "config/user_profile.yaml")

    tz = ZoneInfo(profile.get("timezone", "Asia/Shanghai"))
    now_local = datetime.now(tz)

    raw_dir = project_root / "data/raw"
    proc_dir = project_root / "data/processed"
    state_file = project_root / "data/state/last_run_state.json"
    feedback_file = proc_dir / "feedback.jsonl"

    max_results = int(profile.get("arxiv", {}).get("max_results", 200))
    today_only = bool(profile.get("arxiv", {}).get("today_only", True))
    papers = []
    state = load_last_state(state_file)
    new_papers = []
    list_date_iso: str | None = None

    if today_only:
        try:
            today_ids, list_date_iso = fetch_new_list_ids_with_date(
                category=profile.get("arxiv", {}).get("category", "astro-ph.SR")
            )
            papers = fetch_papers_by_ids(sorted(today_ids))
        except requests.RequestException as exc:
            raise RuntimeError(f"Failed to fetch arXiv /new list: {exc}") from exc
        if not list_date_iso:
            list_date_iso = now_local.date().isoformat()
        # For today_only mode, trust arXiv list/new page as source of truth.
        # Ignore cursor to always include the full current new list.
        new_papers = papers
        print(f"Today list IDs: {len(today_ids)}; list date: {list_date_iso or 'unknown'}")
    else:
        try:
            papers = fetch_recent_sr(max_results=max_results)
        except requests.RequestException as exc:
            raise RuntimeError(f"Failed to fetch arXiv feed: {exc}") from exc

        # Prefer updated-based cursor to capture cross-list/replacement activities.
        last_seen = state.get("last_seen_updated") or state.get("last_seen_published")
        if last_seen:
            last_dt = datetime.fromisoformat(last_seen)
            new_papers = [p for p in papers if p.updated > last_dt]
        else:
            new_papers = papers

    # 按发布时间升序，便于状态更新。
    new_papers.sort(key=lambda x: x.published)

    feedback_records = load_feedback_records(feedback_file)
    feedback_memory = build_feedback_memory(feedback_records)

    scored: list[ScoredPaper] = []
    for p in new_papers:
        total, components, reason = score_paper(p, profile, feedback_memory)
        zh3 = generate_zh_summary_3sent(p.title, p.summary_en)
        scored.append(
            ScoredPaper(
                paper=p,
                interest_score=total,
                reason_1line=reason,
                summary_zh_3sent=zh3,
                topic_score=components["topic"],
                method_score=components["method"],
                history_score=components["history"],
                feedback_score=components["feedback"],
                list_date=list_date_iso,
            )
        )

    stamp = now_local.strftime("%Y-%m-%d")
    save_raw_papers(raw_dir / f"{stamp}.jsonl", new_papers)
    save_scored_papers(proc_dir / f"{stamp}_scored.jsonl", scored)

    notion_enabled = bool(profile.get("notion", {}).get("enabled", True))
    if notion_enabled and scored:
        client = NotionClient.from_env()
        if client is not None:
            client.upsert_scored_papers(scored)

    if papers:
        last_updated = max(p.updated for p in papers).isoformat()
        save_last_state(
            state_file,
            {
                "last_run_local": now_local.isoformat(),
                "last_seen_updated": last_updated,
                "last_processed_count": len(scored),
            },
        )

    print(f"Fetched {len(papers)} papers; processed {len(scored)} new papers.")


if __name__ == "__main__":
    try:
        run_daily(Path(__file__).resolve().parents[1])
    except Exception as exc:
        print(f"[daily_arxiv] {exc}")
        raise SystemExit(1)
