"""Report generation: LLM prompt/client, tolerant parsing and the demo template."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from .validation import format_number

REPORT_HEADINGS = ("服務概況", "主要服務內容", "義工參與", "總結與建議")

SYSTEM_PROMPT = (
    "你是晴光社區服務中心的服務報告撰寫助理。"
    "你只負責把使用者提供的唯讀服務資料寫成繁體中文（zh-HK）報告文字；"
    "你沒有資料庫存取權，不能修改任何資料，也不能自行計算、推測或發明任何數字。"
    "你必須只輸出 JSON，不得輸出任何其他文字。"
)


def _facts_for_prompt(snapshot: dict) -> dict:
    """Project the snapshot to the read-only facts placed in the prompt."""
    stats = snapshot.get("stats") or {}
    activities = [
        {
            "id": activity.get("id"),
            "date": activity.get("date"),
            "title": activity.get("title"),
            "category": activity.get("category"),
            "participants": activity.get("participants"),
            "volunteers": activity.get("volunteers"),
            "volunteer_hours": activity.get("volunteer_hours"),
            "notes": activity.get("notes"),
        }
        for activity in snapshot.get("activities") or []
    ]
    return {"period": snapshot.get("period"), "stats": stats, "activities": activities}


def build_messages(snapshot: dict, title: str) -> list[dict[str, str]]:
    """Build the system + user chat messages for an LLM report request."""
    facts_json = json.dumps(_facts_for_prompt(snapshot), ensure_ascii=False, indent=2)
    user_prompt = (
        "請根據以下唯讀資料撰寫服務報告。\n"
        "必須遵守的規則：\n"
        "1. 以繁體中文（zh-HK）撰寫報告內容。\n"
        "2. 只能使用下方提供的資料，絕對不可以自行計算、加總、推測或發明任何數字。\n"
        "3. 報告中出現的每個數字都必須逐字取自下方資料（例如日期、統計數字、活動名稱或備註內的數字）；"
        "不得創造任何新的數字，也不要自行改寫數字格式。\n"
        "4. 只輸出一個 JSON 物件，不要輸出 Markdown、解釋或其他文字。JSON 必須包含 "
        "\"sections\" 與 \"cited_record_ids\"："
        "{\"sections\": [{\"heading\": \"...\", \"paragraphs\": [\"...\"]}], \"cited_record_ids\": [1, 2]}。\n"
        "5. sections 必須依序使用以下四個標題：服務概況、主要服務內容、義工參與、總結與建議；"
        "每個標題下必須有至少一段非空文字。\n"
        "6. 不要重複加總或推導新的統計數字；如需引用總數，直接原樣使用下方提供的數字。\n\n"
        f"報告標題：{title}\n"
        "唯讀資料：\n"
        f"{facts_json}"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]


def validate_content(raw: Any) -> dict:
    """Validate and normalise the report content shape; raise ``ValueError`` if invalid."""
    if not isinstance(raw, dict):
        raise ValueError("content must be an object")
    sections = raw.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ValueError("sections must be a non-empty list")

    clean_sections: list[dict[str, Any]] = []
    for section in sections:
        if not isinstance(section, dict):
            raise ValueError("each section must be an object")
        heading = section.get("heading")
        if not isinstance(heading, str) or not heading.strip():
            raise ValueError("section heading must be a non-empty string")
        paragraphs = section.get("paragraphs")
        if not isinstance(paragraphs, list) or not paragraphs:
            raise ValueError("section paragraphs must be a non-empty list")
        clean_paragraphs: list[str] = []
        for paragraph in paragraphs:
            if not isinstance(paragraph, str) or not paragraph.strip():
                raise ValueError("each paragraph must be a non-empty string")
            clean_paragraphs.append(paragraph.strip())
        clean_sections.append({"heading": heading.strip(), "paragraphs": clean_paragraphs})

    cited = raw.get("cited_record_ids", [])
    if cited is None:
        cited = []
    if not isinstance(cited, list) or any(
        isinstance(item, bool) or not isinstance(item, int) for item in cited
    ):
        raise ValueError("cited_record_ids must be a list of integers")

    return {"sections": clean_sections, "cited_record_ids": cited}


def parse_llm_output(text: str) -> dict:
    """Tolerantly parse JSON from an LLM reply and validate its report content."""
    if not isinstance(text, str):
        raise ValueError("LLM output must be a string")
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found")
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError("invalid JSON") from exc
    return validate_content(parsed)


def build_demo_content(snapshot: dict) -> dict:
    """Deterministic four-section zh-HK template that only uses snapshot numbers."""
    stats = snapshot["stats"]
    totals = stats["totals"]
    period = snapshot["period"]
    hours_text = format_number(totals["volunteer_hours"])

    overview = (
        f"本報告涵蓋 {period['from']} 至 {period['to']} 的服務記錄，"
        f"共錄得 {totals['activities']} 項活動、{totals['attendee_visits']} 服務人次，"
        f"義工人次為 {totals['volunteers']}，義工服務時數合共 {hours_text} 小時。"
    )

    category_paragraphs = [
        f"{row['category']}：{row['activities']} 項活動，{row['attendee_visits']} 服務人次，"
        f"義工服務 {format_number(row['volunteer_hours'])} 小時。"
        for row in stats["by_category"]
    ]
    sample_titles = [activity["title"] for activity in snapshot["activities"][:3]]
    if sample_titles:
        category_paragraphs.append("期內部分活動包括：" + "、".join(sample_titles) + "。")

    if totals["volunteers"] == 0:
        volunteer_paragraphs = ["期內未錄得義工參與記錄，暫無義工服務時數。"]
    else:
        volunteer_paragraphs = [
            f"期內共有 {totals['volunteers']} 義工人次參與服務，"
            f"義工服務時數合共 {hours_text} 小時。"
        ]

    summary_paragraphs = [
        "整體而言，中心在報告期間持續為區內居民提供多元化的社區服務，涵蓋不同服務類別與服務對象。",
        "建議繼續善用義工的力量，並按各類服務的實際需要調整活動安排，以提升服務質素與覆蓋面。",
    ]

    return {
        "sections": [
            {"heading": "服務概況", "paragraphs": [overview]},
            {"heading": "主要服務內容", "paragraphs": category_paragraphs},
            {"heading": "義工參與", "paragraphs": volunteer_paragraphs},
            {"heading": "總結與建議", "paragraphs": summary_paragraphs},
        ],
        "cited_record_ids": [activity["id"] for activity in snapshot["activities"]],
    }


class DeepSeekClient:
    """Minimal DeepSeek chat-completions client using ``httpx``."""

    def __init__(self, api_key: str, model: str, base_url: str, timeout: float = 60.0) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def complete(self, messages: list[dict]) -> str:
        """Call ``/chat/completions`` and return the assistant message text."""
        response = httpx.post(
            f"{self._base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self._model,
                "messages": messages,
                "temperature": 0.2,
                "max_tokens": 1200,
            },
            timeout=self._timeout,
        )
        response.raise_for_status()
        payload = response.json()
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("DeepSeek 回應格式無效") from exc
        if not isinstance(content, str):
            raise RuntimeError("DeepSeek 回應格式無效")
        return content
