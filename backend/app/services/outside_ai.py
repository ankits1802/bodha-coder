from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.adapters.pdf_text import CREATOR, PRODUCER, TITLE
from app.services.finding import OUTSIDE_AI_SOURCE, Finding

__all__ = [
    "BOILERPLATE",
    "CHATBOTS",
    "EDGE_LINES",
    "EM_DASH_LINES",
    "EM_DASH_SHARE",
    "FINDING_KEY",
    "MARKDOWN_LINES",
    "METADATA_FIELDS",
    "TEXT_LINE_WORDS",
    "WEAK_SIGNALS_NEEDED",
    "Chatbot",
    "DraftReading",
    "Sign",
    "chatbots_named",
    "outside_ai_finding",
    "read_draft_signs",
]


@dataclass(frozen=True)
class Chatbot:
    name: str
    hosts: tuple[str, ...]
    words: tuple[str, ...] = ()
    titles: tuple[str, ...] = ()


CHATBOTS: tuple[Chatbot, ...] = (
    Chatbot("ChatGPT", ("chatgpt.com", "chat.openai.com"), ("ChatGPT",), ("ChatGPT",)),
    Chatbot(
        "Gemini",
        ("gemini.google.com", "bard.google.com", "aistudio.google.com"),
        ("Google Gemini", "Google Bard"),
        ("Gemini",),
    ),
    Chatbot("Claude", ("claude.ai",), (), ("Claude",)),
    Chatbot("Copilot", ("copilot.microsoft.com", "copilot.cloud.microsoft"), ("Microsoft Copilot",), ("Copilot",)),
    Chatbot("Perplexity", ("perplexity.ai",), (), ("Perplexity",)),
    Chatbot("DeepSeek", ("chat.deepseek.com",), ("DeepSeek",), ("DeepSeek",)),
    Chatbot("Grok", ("grok.com",), (), ("Grok",)),
    Chatbot("Le Chat", ("chat.mistral.ai",), (), ("Le Chat",)),
    Chatbot("Meta AI", ("meta.ai",), ("Meta AI",), ("Meta AI",)),
    Chatbot("Poe", ("poe.com",)),
    Chatbot("HuggingChat", ("huggingface.co/chat",), ("HuggingChat",), ("HuggingChat",)),
)

FINDING_KEY = OUTSIDE_AI_SOURCE
HEADER_FOOTER, METADATA = "header_footer", "pdf_metadata"
BOILERPLATE_SIGN, MARKDOWN, EM_DASHES = "boilerplate", "markdown", "em_dashes"
STRONG_SIGNS = (HEADER_FOOTER, METADATA)
METADATA_FIELDS = (TITLE, PRODUCER, CREATOR)
EDGE_LINES = 2
TEXT_LINE_WORDS = 3
EM_DASH_LINES = 5
EM_DASH_SHARE = 0.3
MARKDOWN_LINES = 2
BOILERPLATE_LINES = 1
WEAK_SIGNALS_NEEDED = 2
EVIDENCE_PER_SIGN = 3
EM_DASH = "\u2014"
HIGH, MEDIUM = "High", "Medium"
TITLE_TEXT = "Signs this note was drafted in an outside AI tool"
REASONING = (
    "A note drafted in a public AI tool may mean patient details were shared with a service that has no "
    "business associate agreement. Compliance may want to ask the provider how this note was written."
)
SEPARATORS = "-|\u2013\u2014"
PRINT_STAMP = re.compile(
    r"^(?:\d{1,2}[./]\d{1,2}[./]\d{2,4}|\d{4}-\d{2}-\d{2}),?\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[ap]\.?\s?m\.?)?",
    re.IGNORECASE,
)
PAGE_COUNTER = re.compile(r"https?://\S+\s+(?:\d{1,4}\s*/\s*\d{1,4}|\d{1,4}\s+of\s+\d{1,4})$", re.IGNORECASE)
TABLE_RULE = re.compile(r"^\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?$")
TABLE_ROW = re.compile(r"^\|.*\|$")
MARKUP = (
    re.compile(r"\*\*[^*\n]+\*\*"),
    re.compile(r"^#{2,6}\s+\S"),
    re.compile(r"^(?:-{3}|\*{3}|_{3})$"),
    TABLE_RULE,
)
BOILERPLATE = (
    re.compile(r"^(?:Certainly|Absolutely|Sure|Of course)[!,]"),
    re.compile(r"^Here(?:\s+is|['\u2019]s)\s+(?:a|an|the|your)\b"),
    re.compile(r"\bI hope this helps\b", re.IGNORECASE),
    re.compile(r"\bas an AI\b", re.IGNORECASE),
)
SOFT_BOILERPLATE = (
    re.compile(r"\blet me know if you(?:['\u2019]d| would)? like\b", re.IGNORECASE),
    re.compile(r"\bwould you like me to\b", re.IGNORECASE),
)


@dataclass(frozen=True)
class Sign:
    signal: str
    lines: tuple[str, ...]
    met: bool


@dataclass(frozen=True)
class DraftReading:
    signs: tuple[Sign, ...]
    chatbots: tuple[str, ...]
    text_lines: int

    @property
    def strong(self) -> bool:
        return any(sign.met for sign in self.signs if sign.signal in STRONG_SIGNS)

    @property
    def raised(self) -> bool:
        weak = [sign for sign in self.signs if sign.met and sign.signal not in STRONG_SIGNS]
        return self.strong or len(weak) >= WEAK_SIGNALS_NEEDED


def chatbots_named(text: str, *, title: str | None = None, words: bool = True) -> tuple[str, ...]:
    return tuple(
        matcher.name
        for matcher in _MATCHERS
        if any(pattern.search(text) for pattern in matcher.hosts)
        or (words and any(pattern.search(text) for pattern in matcher.words))
        or (title is not None and any(pattern.search(title) for pattern in matcher.titles))
    )


def read_draft_signs(pages: Sequence[str], metadata: Mapping[str, str]) -> DraftReading:
    page_lines = [_lines(page) for page in pages]
    framing = [(line, _printed(lines)) for lines in page_lines for line in _framing(lines)]
    body = [line for lines in page_lines for line in lines]
    texts = [line for line in body if len(line.split()) >= TEXT_LINE_WORDS]
    hits = [(line, _line_chatbots(line, printed)) for line, printed in framing]
    named = tuple(dict.fromkeys(line for line, bots in hits if bots))
    fields = tuple(name for name in METADATA_FIELDS if _field_chatbots(name, metadata.get(name, "")))
    dashed = tuple(line for line in texts if EM_DASH in line)
    canned = _canned(body)
    marked = _markdown(body)
    signs = (
        Sign(HEADER_FOOTER, named, bool(named)),
        Sign(METADATA, fields, bool(fields)),
        Sign(BOILERPLATE_SIGN, canned, len(canned) >= BOILERPLATE_LINES),
        Sign(MARKDOWN, marked, len(marked) >= MARKDOWN_LINES),
        Sign(EM_DASHES, dashed, len(dashed) >= EM_DASH_LINES and len(dashed) >= EM_DASH_SHARE * len(texts)),
    )
    found = {bot for _, bots in hits for bot in bots}
    found |= {bot for name in fields for bot in _field_chatbots(name, metadata[name])}
    return DraftReading(signs, tuple(sorted(found)), len(texts))


def outside_ai_finding(reading: DraftReading, text_revision: int) -> Finding | None:
    if not reading.raised:
        return None
    met = [sign for sign in reading.signs if sign.met]
    return Finding(
        kind="audit_risk",
        key=FINDING_KEY,
        action="info",
        title=TITLE_TEXT,
        reasoning=REASONING,
        evidence=_evidence(met),
        severity=HIGH if reading.strong else MEDIUM,
        detail={
            "source": OUTSIDE_AI_SOURCE,
            "signals": [sign.signal for sign in met],
            "counts": {sign.signal: len(sign.lines) for sign in reading.signs},
            "text_lines": reading.text_lines,
            "chatbots": list(reading.chatbots),
            "metadata_fields": [field for sign in met if sign.signal == METADATA for field in sign.lines],
            "text_revision": text_revision,
        },
        default_choice="keep",
    )


def _host(host: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w.@-])(?:https?://)?(?:www\.)?{re.escape(host)}(?![\w-])", re.IGNORECASE)


def _word(word: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(word)}(?!\w)")


def _title(name: str) -> re.Pattern[str]:
    return re.compile(rf"(?:^|\s[{re.escape(SEPARATORS)}]\s+){re.escape(name)}\s*$", re.IGNORECASE)


def _whole(name: str) -> re.Pattern[str]:
    return re.compile(rf"^{re.escape(name)}$", re.IGNORECASE)


@dataclass(frozen=True)
class _Matcher:
    name: str
    hosts: tuple[re.Pattern[str], ...]
    words: tuple[re.Pattern[str], ...]
    titles: tuple[re.Pattern[str], ...]
    alone: tuple[re.Pattern[str], ...]


_MATCHERS = tuple(
    _Matcher(
        bot.name,
        tuple(_host(host) for host in bot.hosts),
        tuple(_word(word) for word in bot.words),
        tuple(_title(name) for name in bot.titles),
        tuple(_whole(name) for name in bot.titles),
    )
    for bot in CHATBOTS
)


def _lines(page: str) -> list[str]:
    return [line.strip() for line in page.splitlines() if line.strip()]


def _framing(lines: list[str]) -> list[str]:
    edges = set(range(EDGE_LINES)) | set(range(len(lines) - EDGE_LINES, len(lines)))
    return [line for index, line in enumerate(lines) if index in edges or _is_print_line(line)]


def _is_print_line(line: str) -> bool:
    return PRINT_STAMP.match(line) is not None or PAGE_COUNTER.search(line) is not None


def _printed(lines: list[str]) -> bool:
    return any(PAGE_COUNTER.search(line) for line in lines)


def _line_chatbots(line: str, printed: bool) -> tuple[str, ...]:
    stamp = PRINT_STAMP.match(line)
    title = line[stamp.end() :].strip() if stamp and printed else None
    named = chatbots_named(line, title=title, words=_is_print_line(line))
    alone = tuple(matcher.name for matcher in _MATCHERS if any(pattern.match(line) for pattern in matcher.alone))
    return tuple(dict.fromkeys(named + alone))


def _canned(lines: list[str]) -> tuple[str, ...]:
    strong = {line for line in lines if any(pattern.search(line) for pattern in BOILERPLATE)}
    if not strong:
        return ()
    soft = {line for line in lines if any(pattern.search(line) for pattern in SOFT_BOILERPLATE)}
    return tuple(line for line in lines if line in strong or line in soft)


def _field_chatbots(field: str, value: str) -> tuple[str, ...]:
    return chatbots_named(value, title=value if field == TITLE else None)


def _markdown(lines: list[str]) -> tuple[str, ...]:
    tabled = any(TABLE_RULE.match(line) for line in lines)
    return tuple(
        line
        for line in lines
        if any(pattern.search(line) for pattern in MARKUP) or (tabled and TABLE_ROW.match(line) is not None)
    )


def _evidence(met: Sequence[Sign]) -> tuple[str, ...]:
    quoted = [line for sign in met if sign.signal != METADATA for line in sign.lines[:EVIDENCE_PER_SIGN]]
    return tuple(dict.fromkeys(quoted))
