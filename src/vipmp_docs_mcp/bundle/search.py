from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from .models import Page

_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$")
_WORD = re.compile(r"[a-z0-9]+")
_STOP_WORDS = frozenset(
    _WORD.findall(
        "a an and are as at be by can do does for from how i in is it my of on or that the "
        "this to via what when where which with you your"
    )
)
_SYNONYMS = {
    "3yc": ("three", "year", "commit"),
    "lga": ("large", "government", "agency"),
    "hvd": ("high", "volume", "discount"),
    "hgo": ("high", "growth", "offer"),
    "auth": ("authentication",),
    "refund": ("return",),
    "webhook": ("notification",),
    "moq": ("minimum", "order", "quantity"),
}

# BM25 parameters; the usual defaults.
_SATURATION = 1.2
_LENGTH_WEIGHT = 0.75

_TITLE_WEIGHT = 6
_HEADING_WEIGHT = 3
_SYNONYM_WEIGHT = 0.4
_OTHER_SECTIONS_WEIGHT = 0.15

# The API reference should win ties with guides that discuss the same subject.
_AREA_WEIGHT = {"api": 1.0, "general": 0.6, "sandbox": 0.55, "bridge": 0.55, "ai-kit": 0.55}
_AREA_WORDS = {
    "sandbox": {"sandbox"},
    "bridge": {"bridge", "assistant"},
    "ai-kit": {"kit", "ai"},
}
_NEWS = re.compile(r"/(release-notes|archive|faq)\b")
_NEWS_WORDS = {"release", "new", "change", "upcoming", "faq", "archive"}
_NEWS_WEIGHT = 0.6
_NAME_MATCH_BONUS = 2

# General reference pages should win over the same subject for a single feature.
_REFERENCE_PREFIX = "/vipmp/docs/references/"
_REFERENCE_WEIGHT = 1.2


@dataclass(frozen=True)
class Passage:
    """One section of a page that matched a query."""

    heading: str
    text: str
    score: float
    in_text: bool  # False when only the page title or heading matched.


@dataclass(frozen=True)
class SearchHit:
    """A matching page with its best passages, strongest first."""

    page: Page
    score: float
    passages: list[Passage]


@dataclass(frozen=True)
class _Section:
    page: Page
    heading: str
    text: str
    words: frozenset[str]
    counts: Counter[str]
    length: int


class SearchIndex:
    """Ranks pages for a query using BM25 over their sections.

    Scoring sections rather than whole pages stops long pages that mention everything,
    such as the release notes, from outranking the page about the subject.
    """

    def __init__(self, pages: list[Page]) -> None:
        self._sections = [section for page in pages for section in _split(page)]
        self._frequency = Counter(word for section in self._sections for word in section.counts)
        total = sum(section.length for section in self._sections)
        self._average_length = total / len(self._sections) if self._sections else 1.0

    def search(self, query: str, limit: int = 5, area: str | None = None) -> list[SearchHit]:
        """Return the best pages for a query.

        Args:
            query: Free text.
            limit: Maximum number of pages.
            area: Restrict results to one area, such as ``api`` or ``sandbox``.
        """
        words = set(tokenize(query))
        terms = dict.fromkeys(words, 1.0)
        for word in words:
            for synonym in _SYNONYMS.get(word, ()):
                terms.setdefault(synonym, _SYNONYM_WEIGHT)

        passages: dict[str, list[Passage]] = {}
        pages: dict[str, Page] = {}
        for section in self._sections:
            if area is not None and section.page.area != area:
                continue
            score = self._score(section, terms)
            if score > 0:
                pages[section.page.path] = section.page
                passages.setdefault(section.page.path, []).append(
                    Passage(
                        section.heading, section.text, score, bool(terms.keys() & section.words)
                    )
                )
        hits = [
            _hit(pages[path], found, _page_weight(pages[path], words, area))
            for path, found in passages.items()
        ]
        hits.sort(key=lambda hit: (-hit.score, hit.page.path))
        return hits[: max(limit, 0)]

    def _score(self, section: _Section, terms: dict[str, float]) -> float:
        relative_length = section.length / self._average_length
        dampening = _SATURATION * (1 - _LENGTH_WEIGHT + _LENGTH_WEIGHT * relative_length)
        score = 0.0
        for word, weight in terms.items():
            count = section.counts.get(word, 0)
            if count:
                rarity = len(self._sections) / self._frequency[word]
                saturated = count * (_SATURATION + 1) / (count + dampening)
                score += weight * math.log(1 + rarity) * saturated
        return score


def tokenize(text: str) -> list[str]:
    """Split text into comparable words, dropping stop words and plural endings."""
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return [_stem(word) for word in _WORD.findall(spaced.lower()) if word not in _STOP_WORDS]


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return f"{word[:-3]}y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _split(page: Page) -> list[_Section]:
    sections: list[_Section] = []
    title_words = tokenize(f"{page.title} {page.path.removeprefix('/vipmp')}")
    heading = page.title
    lines: list[str] = []

    def close() -> None:
        text = "\n".join(lines).strip()
        if text:
            words = tokenize(text)
            counts = Counter(words)
            for word in set(title_words):
                counts[word] += _TITLE_WEIGHT
            for word in set(tokenize(heading)):
                counts[word] += _HEADING_WEIGHT
            sections.append(_Section(page, heading, text, frozenset(words), counts, len(words)))

    fenced = False
    for line in page.markdown.splitlines():
        fenced ^= line.lstrip().startswith("```")
        match = None if fenced else _HEADING.match(line)
        if match:
            close()
            heading, lines = match.group(1), []
        else:
            lines.append(line)
    close()
    return sections


def _hit(page: Page, passages: list[Passage], weight: float) -> SearchHit:
    passages.sort(key=lambda passage: -passage.score)
    supporting = [passage for passage in passages[1:] if passage.in_text][:3]
    others = sum(passage.score for passage in supporting) * _OTHER_SECTIONS_WEIGHT
    return SearchHit(page, (passages[0].score + others) * weight, passages)


def _page_weight(page: Page, words: set[str], area: str | None) -> float:
    asked_for = area is not None or bool(words & _AREA_WORDS.get(page.area, set()))
    weight = 1.0 if asked_for else _AREA_WEIGHT.get(page.area, 1.0)
    if _NEWS.search(page.path) and not words & _NEWS_WORDS:
        weight *= _NEWS_WEIGHT
    if page.path.startswith(_REFERENCE_PREFIX):
        weight *= _REFERENCE_WEIGHT
    return weight * (1 + _NAME_MATCH_BONUS * _name_match(page, words))


def _name_match(page: Page, words: set[str]) -> float:
    """Score from 0 to 1 how closely the query restates the page's title or URL."""
    title = set(tokenize(page.title))
    slug = set(tokenize(re.sub(r"^/vipmp(/docs|/sandbox/sandbox-portal)?", "", page.path)))
    if not words:
        return 0.0
    coverage = len(words & (title | slug)) / len(words)
    overlaps = [len(words & name) / len(name) if name else 0.0 for name in (title, slug)]
    return coverage * sum(overlaps) / len(overlaps)
