from __future__ import annotations

import os
from typing import Optional

import requests


def generate_zh_summary_3sent(title: str, abstract_en: str) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if api_key:
        maybe = _openai_summary(title, abstract_en, api_key)
        if maybe:
            return maybe
    return _fallback_summary(title, abstract_en)


def _openai_summary(title: str, abstract_en: str, api_key: str) -> Optional[str]:
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    url = f"{base_url}/responses"
    prompt = (
        "请将下面这篇天体物理论文摘要总结为中文3句话，"
        "要求：第1句写研究对象，第2句写方法/数据，第3句写主要结论与价值。"
        f"\n\nTitle: {title}\nAbstract: {abstract_en}"
    )
    payload = {
        "model": "gpt-4.1-mini",
        "input": prompt,
        "max_output_tokens": 220,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=25)
        resp.raise_for_status()
        data = resp.json()
        text = _extract_response_text(data)
        if text:
            lines = [x.strip() for x in text.replace("\n", " ").split("。") if x.strip()]
            if len(lines) >= 3:
                return "。".join(lines[:3]) + "。"
            return text.strip()
    except Exception:
        return None
    return None


def _extract_response_text(data: dict) -> str:
    output = data.get("output", [])
    chunks = []
    for item in output:
        for content in item.get("content", []):
            if content.get("type") == "output_text":
                chunks.append(content.get("text", ""))
    return " ".join(chunks).strip()


def _fallback_summary(title: str, abstract_en: str) -> str:
    abstract = " ".join(abstract_en.split())
    short = abstract[:360]
    return (
        f"这篇工作聚焦于：{title}。"
        f"作者在摘要中主要描述了研究方法与数据：{short}。"
        "建议结合原文结论段确认其创新点与可复用性。"
    )
