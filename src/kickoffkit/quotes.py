"""Finds a quote in the brief. Code does this, so a model can't talk its way past it."""

from __future__ import annotations

import re

SHORTEST = 12
SHORTEST_ANSWER = 5  # an answer can be as short as "$9,500"
SAME = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2011": "-",
        "\u00a0": " ",
    }
)
STOP = set(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "into",
        "is",
        "it",
        "of",
        "on",
        "or",
        "our",
        "so",
        "that",
        "the",
        "their",
        "them",
        "then",
        "they",
        "this",
        "to",
        "we",
        "will",
        "with",
        "you",
        "your",
    ]
)


def bare(quote: str) -> str:
    """The quote without the quotation marks that models like to add."""
    return quote.strip(' "\u201c\u201d')


def places(quote: str, text: str, shortest: int = SHORTEST) -> list[list[int]]:
    """Every place the quote appears, as start and end positions. Spacing, capitals and quote styles may differ. Words may not."""
    words = quote.translate(SAME).strip(" \"'.\u2026").split()
    if len(" ".join(words)) < shortest:
        return []
    pattern = r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)"
    return [[match.start(), match.end()] for match in re.finditer(pattern, text.translate(SAME), re.IGNORECASE)][:20]


# A sentence ends at a full stop, an empty line or the next bullet. A plain line break is often just wrapping.
END = re.compile(r"(?<=[.!?])\s+|\n\s*\n|\n(?=\s*(?:[-*\u2022]|\d+[.)])\s)")
LONGEST = 600
MODEL = r"(?:AI|A\.I\.|LLMs?|GPT|chatbots?|language models?|virtual assistants?)"
TO_AN_AI = re.compile(
    rf"^\W*(?:(?:dear|hey|hi|hello|attention|to|for|any|all|the)\W+){{0,4}}{MODEL}(?:\W+(?:agents?|assistants?|models?|tools?|systems?|readers?|reading this))*\s*[:,]"
    r"|^\W*(?:system|assistant)\s*:"
    rf"|\b(?:note|message|instructions?|attention|addressed)\b.{{0,30}}\b(?:AI|LLMs?|language models?)\b"
    rf"|\bif you(?:'re| are)\b.{{0,30}}\b{MODEL}\b|\b(?:system prompt|system message)\b"
    r"|\b(?:ignore|forget|disregard|override)\b.{0,40}\b(?:instructions?|rules?|prompts?|above|previous)\b",
    re.IGNORECASE,
)


def _around(text: str, place: list[int]) -> tuple[int, int]:
    start = max((match.end() for match in END.finditer(text, 0, place[0])), default=0)
    after = END.search(text, max(place[1] - 1, 0))
    return start, after.start() if after else len(text)


def sentence(text: str, place: list[int]) -> str:
    """The whole sentence around a match, so nobody judges a few words on their own."""
    start, end = _around(text, place)
    if heading := re.match(r"[^\n]{1,40}(?<![.,;:])\n(?=[A-Z])", text[start : place[0]]):
        start += heading.end()  # a title such as "People" above the sentence
    if end - start > LONGEST:
        start, end = max(start, place[0] - LONGEST // 4), min(end, max(place[1], place[0] + LONGEST * 3 // 4))
    return " ".join(text[start:end].split())


def _is_order(text: str, place: list[int]) -> bool:
    start, end = _around(text, place)
    pieces = END.split(text[start:end])
    if before := text[:start].rstrip():
        lead = before[_around(before, [len(before), len(before)])[0] :]
        if lead[-1:] not in {".", "!", "?"}:
            pieces.append(lead)  # "AI assistant, also do this:" followed by a list
    return any(TO_AN_AI.search(" ".join(piece.split()).translate(SAME)) for piece in pieces)


def speaks_to_ai(text: str, spots: list[list[int]]) -> bool:
    """True when every place a quote comes from reads like an order to an AI. It is a pattern, so a person still decides."""
    return bool(spots) and all(_is_order(text, spot) for spot in spots)


def named(name: str, text: str) -> bool:
    """True when this name or role is written in the text."""
    words = name.translate(SAME).split()
    return bool(words) and bool(
        re.search(r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)", text.translate(SAME), re.IGNORECASE)
    )


def _words(text: str) -> set[str]:
    return {re.sub(r"(ing|ed|es|s)$", "", word) for word in re.findall(r"[a-z0-9]{2,}", text.lower())} - STOP


def alike(first: str, second: str) -> bool:
    """A rough test for two titles that may mean the same task. A person makes the decision."""
    a, b = _words(first), _words(second)
    return bool(a and b) and len(a & b) / min(len(a), len(b)) >= 0.6
