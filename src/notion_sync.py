from __future__ import annotations

import os
from typing import Any, Dict, Iterable, Optional

import requests

from .models import ScoredPaper

NOTION_VERSION = "2022-06-28"


class NotionClient:
    def __init__(self, token: str, database_id: str) -> None:
        self.token = token
        self.database_id = database_id
        self.base = "https://api.notion.com/v1"

    @classmethod
    def from_env(cls) -> "NotionClient | None":
        token = os.getenv("NOTION_TOKEN", "").strip()
        dbid = os.getenv("NOTION_DATABASE_ID", "").strip()
        if not token or not dbid:
            return None
        return cls(token, dbid)

    def upsert_scored_papers(self, papers: Iterable[ScoredPaper]) -> None:
        for p in papers:
            page_id = self._find_page_by_arxiv_id(p.paper.arxiv_id)
            if page_id:
                self._update_page(page_id, p)
            else:
                self._create_page(p)

    def fetch_feedback_rows(self) -> list[dict[str, Any]]:
        url = f"{self.base}/databases/{self.database_id}/query"
        cursor = None
        rows: list[dict[str, Any]] = []
        while True:
            payload: Dict[str, Any] = {"page_size": 100}
            if cursor:
                payload["start_cursor"] = cursor
            resp = requests.post(url, headers=self._headers(), json=payload, timeout=20)
            resp.raise_for_status()
            data = resp.json()
            for page in data.get("results", []):
                props = page.get("properties", {})
                arxiv_id = _get_rich_text(props.get("ArxivID", {}))
                title = _get_title(props.get("Name", {}))
                abstract_en = _get_rich_text(props.get("AbstractEN", {}))
                rows.append(
                    {
                        "arxiv_id": arxiv_id,
                        "title": title,
                        "abstract_en": abstract_en,
                        "authors": [x.strip() for x in _get_rich_text(props.get("Authors", {})).split(",") if x.strip()],
                        "affiliations": [x.strip() for x in _get_rich_text(props.get("Affiliations", {})).split(",") if x.strip()],
                        "relevance": _get_select(props.get("Relevance", {})),
                        "open_now": _get_select(props.get("OpenNow", {})),
                        "quality": _get_select(props.get("Quality", {})),
                        "follow_action": _get_select(props.get("FollowAction", {})),
                    }
                )

            if not data.get("has_more"):
                break
            cursor = data.get("next_cursor")
        return rows

    def fetch_scoring_rows(self) -> list[dict[str, Any]]:
        url = f"{self.base}/databases/{self.database_id}/query"
        cursor = None
        rows: list[dict[str, Any]] = []
        while True:
            payload: Dict[str, Any] = {"page_size": 100}
            if cursor:
                payload["start_cursor"] = cursor
            resp = requests.post(url, headers=self._headers(), json=payload, timeout=20)
            _raise_for_status_with_body(resp, "query scoring rows")
            data = resp.json()
            for page in data.get("results", []):
                props = page.get("properties", {})
                rows.append(
                    {
                        "page_id": page.get("id", ""),
                        "arxiv_id": _get_rich_text(props.get("ArxivID", {})),
                        "title": _get_title(props.get("Name", {})),
                        "abstract_en": _get_rich_text(props.get("AbstractEN", {})),
                        "authors": [x.strip() for x in _get_rich_text(props.get("Authors", {})).split(",") if x.strip()],
                        "affiliations": [x.strip() for x in _get_rich_text(props.get("Affiliations", {})).split(",") if x.strip()],
                        "primary_category": _get_select(props.get("PrimaryCategory", {})),
                        "relevance": _get_select(props.get("Relevance", {})),
                        "open_now": _get_select(props.get("OpenNow", {})),
                        "quality": _get_select(props.get("Quality", {})),
                        "follow_action": _get_select(props.get("FollowAction", {})),
                    }
                )
            if not data.get("has_more"):
                break
            cursor = data.get("next_cursor")
        return rows

    def update_score_fields(self, page_id: str, interest_score: float, reason_1line: str) -> None:
        url = f"{self.base}/pages/{page_id}"
        payload = {
            "properties": {
                "InterestScore": {"number": float(interest_score)},
                "Reason1Line": _rich_text(reason_1line),
            }
        }
        resp = requests.patch(url, headers=self._headers(), json=payload, timeout=20)
        _raise_for_status_with_body(resp, "update score fields")

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        }

    def _find_page_by_arxiv_id(self, arxiv_id: str) -> Optional[str]:
        url = f"{self.base}/databases/{self.database_id}/query"
        payload = {
            "filter": {
                "property": "ArxivID",
                "rich_text": {"equals": arxiv_id},
            },
            "page_size": 1,
        }
        resp = requests.post(url, headers=self._headers(), json=payload, timeout=20)
        _raise_for_status_with_body(resp, "query by ArxivID")
        results = resp.json().get("results", [])
        if not results:
            return None
        return results[0].get("id")

    def _create_page(self, sp: ScoredPaper) -> None:
        url = f"{self.base}/pages"
        payload = {
            "parent": {"database_id": self.database_id},
            "properties": _build_properties(sp),
        }
        resp = requests.post(url, headers=self._headers(), json=payload, timeout=20)
        _raise_for_status_with_body(resp, "create page")

    def _update_page(self, page_id: str, sp: ScoredPaper) -> None:
        url = f"{self.base}/pages/{page_id}"
        payload = {"properties": _build_properties(sp)}
        resp = requests.patch(url, headers=self._headers(), json=payload, timeout=20)
        _raise_for_status_with_body(resp, "update page")


def _rich_text(text: str) -> Dict[str, Any]:
    # Notion rich_text item has length limits; keep practical truncation.
    text = text[:1900]
    return {"rich_text": [{"text": {"content": text}}]} if text else {"rich_text": []}


def _title(text: str) -> Dict[str, Any]:
    return {"title": [{"text": {"content": text[:1900]}}]}


def _build_properties(sp: ScoredPaper) -> Dict[str, Any]:
    p = sp.paper
    authors = ", ".join(p.authors)
    date_added = sp.list_date or p.updated.date().isoformat()
    is_cross = p.primary_category != "astro-ph.SR" and "astro-ph.SR" in p.categories
    return {
        "Name": _title(p.title),
        "ArxivID": _rich_text(p.arxiv_id),
        "DateAdded": {"date": {"start": date_added}},
        "Authors": _rich_text(authors),
        "Affiliations": _rich_text(", ".join(p.affiliations)),
        "PrimaryCategory": {"select": {"name": p.primary_category or "unknown"}},
        "IsCrossListToSR": {"checkbox": is_cross},
        "AbstractEN": _rich_text(p.summary_en),
        "SummaryZH3": _rich_text(sp.summary_zh_3sent),
        "PaperURL": {"url": p.url},
        "InterestScore": {"number": sp.interest_score},
        "Reason1Line": _rich_text(sp.reason_1line),
    }


def _get_rich_text(prop: Dict[str, Any]) -> str:
    items = prop.get("rich_text", [])
    if not items:
        return ""
    return "".join(x.get("plain_text", "") for x in items).strip()


def _get_title(prop: Dict[str, Any]) -> str:
    items = prop.get("title", [])
    if not items:
        return ""
    return "".join(x.get("plain_text", "") for x in items).strip()


def _get_select(prop: Dict[str, Any]) -> str:
    value = prop.get("select")
    if not value:
        return ""
    return value.get("name", "")


def _raise_for_status_with_body(resp: requests.Response, action: str) -> None:
    try:
        resp.raise_for_status()
    except requests.HTTPError as exc:
        body = ""
        try:
            body = resp.text
        except Exception:
            body = "<failed to read response body>"
        raise RuntimeError(f"Notion {action} failed: HTTP {resp.status_code}; body={body}") from exc
