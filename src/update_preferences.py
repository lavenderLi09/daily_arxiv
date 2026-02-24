from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

import yaml

from .config import load_profile
from .storage import load_feedback_records


def run_weekly_update(project_root: Path) -> None:
    cfg_path = project_root / "config/user_profile.yaml"
    feedback_path = project_root / "data/processed/feedback.jsonl"

    profile = load_profile(cfg_path)
    feedback = load_feedback_records(feedback_path)
    if not feedback:
        print("No feedback records found. Skip update.")
        return

    strong_pos = [
        r
        for r in feedback
        if r.get("relevance") == "契合"
        and r.get("quality") == "高质量"
        and r.get("follow_action") == "持续关注"
    ]
    strong_neg = [r for r in feedback if r.get("quality") == "低质量" and r.get("follow_action") == "不持续关注"]

    author_counter = Counter()
    aff_counter = Counter()
    for r in strong_pos:
        for a in r.get("authors", []):
            author_counter[a] += 1
        for aff in r.get("affiliations", []):
            aff_counter[aff] += 1

    scoring = profile.setdefault("scoring", {})
    tracked_authors = set(scoring.get("tracked_authors", []))
    tracked_affs = set(scoring.get("tracked_affiliations", []))

    for author, cnt in author_counter.most_common(50):
        if cnt >= 2:
            tracked_authors.add(author)

    for aff, cnt in aff_counter.most_common(50):
        if cnt >= 2:
            tracked_affs.add(aff)

    scoring["tracked_authors"] = sorted(tracked_authors)
    scoring["tracked_affiliations"] = sorted(tracked_affs)

    _rebalance_weights(profile, len(strong_pos), len(strong_neg))

    backup = cfg_path.with_suffix(".yaml.bak")
    backup.write_text(cfg_path.read_text(encoding="utf-8"), encoding="utf-8")
    cfg_path.write_text(yaml.safe_dump(profile, allow_unicode=True, sort_keys=False), encoding="utf-8")

    print(
        f"Updated profile. +{len(tracked_authors)} tracked authors, "
        f"+{len(tracked_affs)} tracked affiliations. Backup: {backup.name}"
    )


def _rebalance_weights(profile: Dict[str, Any], positive_n: int, negative_n: int) -> None:
    scoring = profile.setdefault("scoring", {})
    w = scoring.setdefault(
        "weights",
        {
            "topic_match": 0.35,
            "method_match": 0.25,
            "author_affiliation_history": 0.20,
            "feedback_similarity": 0.20,
        },
    )

    # More feedback -> trust feedback_similarity and history a bit more.
    total_feedback = positive_n + negative_n
    shift = min(0.08, total_feedback / 500)

    w["feedback_similarity"] = min(0.30, 0.20 + shift)
    w["author_affiliation_history"] = min(0.30, 0.20 + shift / 2)
    w["topic_match"] = max(0.20, 0.35 - shift)
    w["method_match"] = max(0.15, 0.25 - shift / 2)

    s = sum(w.values())
    if s <= 0:
        return
    for k in list(w.keys()):
        w[k] = round(float(w[k]) / s, 4)


if __name__ == "__main__":
    run_weekly_update(Path(__file__).resolve().parents[1])
