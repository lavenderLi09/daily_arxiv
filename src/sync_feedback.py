from __future__ import annotations

import json
from pathlib import Path

from .config import load_env_file
from .notion_sync import NotionClient


def run_sync_feedback(project_root: Path) -> None:
    load_env_file(project_root / ".env")
    client = NotionClient.from_env()
    if client is None:
        print("Missing NOTION_TOKEN / NOTION_DATABASE_ID. Skip feedback sync.")
        return

    rows = client.fetch_feedback_rows()
    valid = [
        r
        for r in rows
        if r.get("relevance") or r.get("open_now") or r.get("quality") or r.get("follow_action")
    ]

    out = project_root / "data/processed/feedback.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for r in valid:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Fetched {len(rows)} rows from Notion; saved {len(valid)} labeled feedback rows.")


if __name__ == "__main__":
    run_sync_feedback(Path(__file__).resolve().parents[1])
