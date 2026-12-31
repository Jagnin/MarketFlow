"""A deterministic editorial shortlist, independent of model access and traffic data."""

import re
import unicodedata
from dataclasses import dataclass
from heapq import nlargest

from app.intelligence.models import Signal
from app.intelligence.prompt import CHECK, STYLE
from app.library.service import name_key

from .schemas import Content, Finding, Focus, Recommendation

_HAN = re.compile(r"[一-鿿㐀-䶿]+")
_WORD = re.compile(r"[a-z][a-z0-9]+")
_GENERIC = {
    "产品",
    "行业",
    "用户",
    "项目",
    "目标",
    "市场",
    "读者",
    "内容",
    "提升",
    "增加",
    "希望",
    "需要",
    "提高",
    "了解",
    "一个",
    "帮助",
    "以及",
    "使用",
    "场景",
    "相关",
    "the",
    "for",
    "and",
    "with",
    "to",
    "of",
    "in",
    "on",
    "an",
    "is",
    "our",
}
_CUES = re.compile(
    r"希望|想要|能否|困扰|痛点|反馈|求助|不方便|亟需|\b(?:needs?|wish|request|struggle)\b",
    re.I,
)


@dataclass(frozen=True)
class _Match:
    score: int
    reason: str


def _terms(field: str) -> list[str]:
    # Also consider short contiguous Chinese phrases without needing a word segmenter.
    value = name_key(field)
    terms = set(_WORD.findall(value))
    for run in _HAN.findall(value):
        if len(run) > 1:
            terms.add(run)
        for n in (2, 3, 4):
            terms.update(run[i : i + n] for i in range(len(run) - n + 1))
    return sorted(terms - _GENERIC, key=lambda term: (-len(term), term))


def _criteria(focus: Focus):
    return [
        ("项目", _terms(focus.name), 4),
        ("读者", _terms(focus.audience), 3),
        ("目标", _terms(focus.goal), 3),
        ("场景", _terms(focus.scene) if focus.scene != "自定义项目" else [], 1),
    ]


def _match(criteria, signal: Signal) -> _Match:
    text = name_key(signal.title + "\n" + signal.summary)
    words = set(_WORD.findall(text))
    score = {"用户需求": 2, "产品更新": 1}.get(signal.category, 0)
    hits = []
    for label, terms, weight in criteria:
        for term in terms:
            if term in words or (_HAN.fullmatch(term) and term in text):
                hits.append(f"{label}「{_clip(term, 14)}」")
                score += weight
                break  # Repeating a keyword never raises the priority.
    if hits:
        reason = "与" + "、".join(hits) + "有关键词重合。"
    elif signal.category == "用户需求":
        reason = "有直接的需求记录，仍需确认是否适用于目标读者。"
    else:
        reason = "未发现与项目定位直接重合的关键词，先确认读者是否关心。"
    return _Match(score, reason)


def select_signals(focus: Focus, signals: list[Signal]) -> list[Signal]:
    """Rank the caller's project/day selection, excluding any archived evidence."""
    criteria = _criteria(focus)
    return nlargest(
        5,
        (signal for signal in signals if not signal.archived),
        key=lambda s: (_match(criteria, s).score, s.observed_on, s.id),
    )


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    text = "".join(c for c in text if unicodedata.category(c) not in {"Cc", "Cf", "Cs"})
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _finding(signal: Signal, *, possible: bool = False) -> Finding:
    label = "待核实的需求" if possible else signal.category
    title = _clip(signal.title, 58)
    summary = _clip(signal.summary, 110)
    detail = "" if not summary or summary == title else f"。{summary}"
    return Finding(text=f"{label}线索「{title}」{detail}", signal_ids=[signal.id])


_TOPIC = {
    "用户需求": "从用户反馈到解决办法",
    "行业动态": "变化前后要核对什么",
    "产品更新": "新旧版本使用指南",
    "竞品观察": "如何在相同条件下比较",
}
_ANGLE = {
    "用户需求": "请读者还原遇到困难的具体步骤，比较现有做法和备选办法。",
    "行业动态": "回看公告原文，解释哪些人可能受影响、哪些人可以暂缓行动。",
    "产品更新": "用同一项任务检查更新前后的差异，列出试用条件和不适用的情况。",
    "竞品观察": "用同一任务逐项核对成本、限制和操作步骤，只记录有依据的差别。",
}


def local(focus: Focus, signals: list[Signal]) -> Content:
    """Summarize selected records only. Recommendations never claim measured popularity."""
    if not 1 <= len(signals) <= 5 or any(s.archived for s in signals):
        raise ValueError("请选择一至五条有效情报。")
    criteria = _criteria(focus)
    changes = [_finding(s) for s in signals if s.category != "用户需求"]
    needs = [_finding(s) for s in signals if s.category == "用户需求"]
    needs.extend(
        _finding(s, possible=True)
        for s in signals
        if s.category != "用户需求" and _CUES.search(s.title + " " + s.summary)
    )
    ideas = []
    seen = set()
    for signal in signals:
        category = signal.category
        topic = f"{_TOPIC[category]} · {_clip(signal.title, 64)}"
        if name_key(topic) in seen:
            continue
        seen.add(name_key(topic))
        match = _match(criteria, signal)
        ideas.append(
            Recommendation(
                priority="优先" if match.score >= 4 else "关注" if match.score >= 2 else "备选",
                topic=topic,
                angle=f"面向{focus.audience}。{_ANGLE[category]}{STYLE[focus.channel]}",
                reason=match.reason + CHECK[category],
                signal_ids=[signal.id],
            )
        )
        if len(ideas) == 3:
            break
    lead = signals[0]
    destination = f"在{focus.channel}" if focus.channel != "通用" else ""
    action = Finding(
        text=(
            f"先核对「{_clip(lead.title, 52)}」。{CHECK[lead.category]}"
            f"核实后再决定是否{destination}准备{focus.kind}。"
        ),
        signal_ids=[lead.id],
    )
    return Content(changes=changes[:3], needs=needs[:3], ideas=ideas, action=action)
