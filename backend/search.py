"""Page-aware hybrid retrieval with reciprocal rank fusion and diversity."""

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from .config import bounded, check


def normalize(text):
    return " ".join(text.split())


def split(pages):
    output = []
    for loc, raw in pages:
        check(isinstance(loc, str) and isinstance(raw, str), "Unreadable page.")
        text = normalize(raw)
        start = 0
        while start < len(text):
            end = min(start + 1100, len(text))
            if end < len(text):
                space = text.rfind(" ", start, end + 1)
                if space > start + 700:
                    end = space
            output.append({"loc": loc, "text": text[start:end].strip()})
            check(len(output) <= 1200, "Split this file into smaller sections before uploading.")
            if end == len(text):
                break
            start = end - 160
    return output


COMMON = {
    "what",
    "when",
    "which",
    "why",
    "how",
    "are",
    "who",
    "is",
    "was",
    "were",
    "can",
    "the",
    "and",
    "ask",
    "does",
    "where",
    "did",
    "in",
    "a",
    "of",
    "has",
    "have",
    "on",
    "or",
    "to",
    "there",
    "according",
    "please",
    "my",
    "me",
    "about",
    "for",
    "these",
    "that",
    "with",
    "from",
    "this",
    "it",
    "do",
    "you",
    "tell",
    "document",
    "file",
    "pdf",
    "give",
    "describe",
    "them",
    "show",
}


def words(text):
    # Include combining marks in words, including Hindi vowel signs.
    tokens = "".join(
        c if c.isalnum() or unicodedata.category(c)[0] == "M" else " " for c in text.lower()
    ).split()
    return [w for w in tokens if w not in COMMON]


def cosine(a, b):
    if not a or not b or len(a) != len(b):
        return 0
    return math.sumprod(a, b) / (math.sqrt(math.sumprod(a, a) * math.sumprod(b, b)) or 1)


def scope_rows(rows, query):
    refs = re.findall(
        r"\b(?:slide|page)s?\s*#?\s*(\d{1,4})(?:\s*(?:[-–—]|to|through)\s*(\d{1,4}))?((?:\s*(?:,|and|&)\s*\d{1,4})*)",
        query,
        re.IGNORECASE,
    )
    if not refs:
        return rows
    allowed = set()
    for start, end, more in refs:
        allowed.update(range(int(start), min(100, int(end or start)) + 1))
        allowed.update(map(int, re.findall(r"\d+", more)))
    return [
        row
        for row in rows
        if (m := re.match(r"(?:Slide|Page) (\d+)", row["loc"])) and int(m[1]) in allowed
    ]


@dataclass
class Hit:
    row: dict
    dense: float
    literal: bool
    lex: float = 0
    score: float = 0
    redundancy: float = 0


def rank(rows, query, vector=None, include_overview=False):
    scoped = scope_rows(rows, query)
    explicit = scoped is not rows
    if not scoped:
        return []
    terms = list(dict.fromkeys(words(query)))[:40]
    literals = re.findall(r'["“]([^"”]{2,120})["”]', query.lower())
    overview = include_overview or re.search(
        r"summari[sz]|overview|main points|key (ideas|points)|compare|summary|highlights",
        query,
        re.IGNORECASE,
    )
    phrase = " ".join(terms)
    tokens = [words(row["text"]) for row in scoped]
    avg = sum(map(len, tokens)) / len(tokens) or 1
    counts = [Counter(t) for t in tokens]
    dfs = {term: sum(term in c for c in counts) for term in terms}
    idf = {t: math.log(1 + (len(scoped) - n + 0.5) / (n + 0.5)) for t, n in dfs.items()}
    docs = []
    for row, bag, freq in zip(scoped, tokens, counts):
        hit = Hit(
            row, cosine(vector, row.get("vec")), any(s in row["text"].lower() for s in literals)
        )
        penalty = 1.2 * (0.25 + 0.75 * len(bag) / avg)
        hit.lex = sum(idf[t] * freq[t] * 2.2 / (freq[t] + penalty) for t in terms)
        if len(terms) > 1 and phrase in " ".join(bag):
            hit.lex += 2
        docs.append(hit)
    for key, eligible in [
        ("lex", [d for d in docs if d.lex > 0]),
        ("dense", [d for d in docs if d.dense >= 0.48]),
    ]:
        for i, d in enumerate(sorted(eligible, key=lambda x: getattr(x, key), reverse=True)):
            d.score += 1 / (30 + i)
    pool = [d for d in docs if explicit or d.literal or d.lex > 0 or d.dense >= 0.56 or overview]
    chosen = []
    seen, locations, unique = set(), set(), set()

    def merit(d):
        file = d.row["file"]
        return (
            d.score
            + 0.12 * d.literal
            + max(0, d.dense) * 0.018
            + min(d.lex, 6) * 0.003
            + (0 if file in seen else 0.06 if overview else 0.014)
            - 0.009 * ((file, d.row["loc"]) in locations)
            - 0.026 * d.redundancy
        )

    while pool and len(chosen) < 9:
        hit = pool.pop(max(range(len(pool)), key=lambda j: merit(pool[j])))
        row = hit.row
        location = row["file"], row["loc"]
        identity = (location if explicit or overview else None, row["text"])
        if identity in unique:
            continue
        unique.add(identity)
        locations.add(location)
        if row.get("vec") and len(chosen) < 8:
            for item in pool:
                item.redundancy = max(item.redundancy, cosine(item.row.get("vec"), row["vec"]))
        chosen.append(row)
        seen.add(row["file"])
    return chosen


def evidence(rows, raw):
    accepted = []
    if not isinstance(raw, list):
        return accepted
    for value in raw[:8]:
        if (
            not isinstance(value, dict)
            or type(value.get("id")) is not int
            or not 1 <= value["id"] <= len(rows)
            or not bounded(value.get("quote"), 800)
        ):
            continue
        row = rows[value["id"] - 1]
        quote = normalize(value["quote"])
        if len(quote) < 6 or quote not in row["text"] or any(c["quote"] == quote for c in accepted):
            continue
        accepted.append(
            {
                "file": row["file"],
                "name": row["name"],
                "location": row["loc"],
                "quote": quote,
                "claim": normalize(value["claim"]) if bounded(value.get("claim"), 500) else "",
            }
        )
    return accepted


def supported_numbers(claim, quote):
    def numbers(s):
        return set(re.findall(r"[-+]?\d+(?:[.,:/-]\d+)*%?", s))

    return numbers(claim) <= numbers(quote)
