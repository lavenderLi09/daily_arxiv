from __future__ import annotations

from datetime import datetime
import re
from typing import List, Sequence, Set, Tuple
from urllib.parse import urlencode
from xml.etree import ElementTree

import requests
from dateutil import parser as dt_parser

from .models import Paper

ARXIV_API = "https://export.arxiv.org/api/query"
ARXIV_LIST_BASE = "https://arxiv.org/list"
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}


def fetch_recent_sr(max_results: int = 200) -> List[Paper]:
    params = {
        "search_query": "cat:astro-ph.SR",
        "start": 0,
        "max_results": max_results,
        "sortBy": "lastUpdatedDate",
        "sortOrder": "descending",
    }
    url = f"{ARXIV_API}?{urlencode(params)}"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    return _parse_feed(resp.text)


def fetch_papers_by_ids(arxiv_ids: Sequence[str], batch_size: int = 100) -> List[Paper]:
    """
    Fetch papers by explicit arXiv IDs (versionless IDs are fine), preserving full metadata.
    """
    clean_ids = [strip_version(x.strip()) for x in arxiv_ids if x and x.strip()]
    if not clean_ids:
        return []

    out: List[Paper] = []
    seen = set()
    for i in range(0, len(clean_ids), batch_size):
        chunk = clean_ids[i : i + batch_size]
        params = {
            "id_list": ",".join(chunk),
            "start": 0,
            "max_results": len(chunk),
        }
        url = f"{ARXIV_API}?{urlencode(params)}"
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        papers = _parse_feed(resp.text)
        for p in papers:
            key = strip_version(p.arxiv_id)
            if key in seen:
                continue
            seen.add(key)
            out.append(p)
    return out


def fetch_new_list_ids(category: str = "astro-ph.SR", show: int = 2000) -> Set[str]:
    """
    Fetch arXiv category /new page and return the current new-list IDs (versionless),
    e.g., {"2602.20101", ...}. This aligns with what users see on arxiv.org/list/<cat>/new.
    """
    ids, _ = fetch_new_list_ids_with_date(category=category, show=show)
    return ids


def fetch_new_list_ids_with_date(category: str = "astro-ph.SR", show: int = 2000) -> Tuple[Set[str], str | None]:
    """
    Return (ids, list_date_iso) parsed from arXiv /new page.
    list_date_iso is YYYY-MM-DD when a heading date like "Tue, 24 Feb 2026" is found.
    """
    url = f"{ARXIV_LIST_BASE}/{category}/new?show={show}"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    html = resp.text

    list_date = _extract_list_date_iso(html)

    # Extract IDs by section chunks: include New + Cross submissions, exclude Replacements.
    ids = set()
    headings = list(re.finditer(r"<h3>(.*?)</h3>", html, flags=re.DOTALL | re.IGNORECASE))
    used_section_parser = False
    for idx, hm in enumerate(headings):
        heading = " ".join(hm.group(1).split()).lower()
        if "new submissions" not in heading and "cross submissions" not in heading:
            continue
        used_section_parser = True
        start = hm.end()
        end = headings[idx + 1].start() if idx + 1 < len(headings) else len(html)
        chunk = html[start:end]
        for m in re.finditer(r'href\s*=\s*"/abs/([^"#?]+)"', chunk):
            raw = m.group(1).strip()
            if raw:
                ids.add(strip_version(raw))

    if not used_section_parser:
        # Fallback for older templates.
        block_match = re.search(r"<dl id='articles'>(.*?)</dl>", html, flags=re.DOTALL)
        source = block_match.group(1) if block_match else html
        for m in re.finditer(r'href\s*=\s*"/abs/([^"#?]+)"', source):
            raw = m.group(1).strip()
            if raw:
                ids.add(strip_version(raw))
    return ids, list_date


def _parse_feed(xml_text: str) -> List[Paper]:
    root = ElementTree.fromstring(xml_text)
    entries = []
    for entry in root.findall("atom:entry", NS):
        id_text = _text(entry, "atom:id")
        if not id_text:
            continue
        arxiv_id = id_text.rsplit("/", 1)[-1]
        title = " ".join((_text(entry, "atom:title") or "").split())
        summary = " ".join((_text(entry, "atom:summary") or "").split())
        categories = [c.attrib.get("term", "") for c in entry.findall("atom:category", NS)]
        primary = ""
        pcat = entry.find("arxiv:primary_category", NS)
        if pcat is not None:
            primary = pcat.attrib.get("term", "")
        authors = []
        affiliations = []
        for author in entry.findall("atom:author", NS):
            name = _text(author, "atom:name")
            if name:
                authors.append(name)
            aff = _text(author, "arxiv:affiliation")
            if aff:
                affiliations.append(aff)

        published = dt_parser.isoparse(_text(entry, "atom:published") or "")
        updated = dt_parser.isoparse(_text(entry, "atom:updated") or "")

        entries.append(
            Paper(
                arxiv_id=arxiv_id,
                title=title,
                authors=authors,
                summary_en=summary,
                categories=categories,
                primary_category=primary,
                published=published,
                updated=updated,
                url=id_text,
                affiliations=affiliations,
            )
        )
    return entries


def _text(node: ElementTree.Element, path: str) -> str | None:
    elem = node.find(path, NS)
    if elem is None or elem.text is None:
        return None
    return elem.text.strip()


def strip_version(arxiv_id: str) -> str:
    # 2602.20101v1 -> 2602.20101
    return re.sub(r"v\d+$", "", arxiv_id)


def _extract_list_date_iso(html: str) -> str | None:
    # Primary format on list/new page:
    # "Showing new listings for Tuesday, 24 February 2026"
    m = re.search(
        r"Showing\s+new\s+listings\s+for\s+([A-Za-z]+,\s+\d{1,2}\s+[A-Za-z]+\s+\d{4})",
        html,
        flags=re.IGNORECASE,
    )
    if not m:
        # Fallback format: "Tue, 24 Feb 2026"
        m = re.search(r"([A-Za-z]{3},\s+\d{1,2}\s+[A-Za-z]{3}\s+\d{4})", html)
        if not m:
            return None
        token = " ".join(m.group(1).split())
        try:
            dt = datetime.strptime(token, "%a, %d %b %Y")
        except ValueError:
            return None
        return dt.date().isoformat()

    token = " ".join(m.group(1).split())
    try:
        dt = datetime.strptime(token, "%A, %d %B %Y")
    except ValueError:
        return None
    return dt.date().isoformat()
