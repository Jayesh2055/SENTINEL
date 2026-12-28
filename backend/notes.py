"""Slide-by-slide notes and ordered whole-presentation explanations."""

import re

from . import prompts
from .config import check
from .ollama import MODEL_ERRORS, complete
from .router import is_deck
from .search import normalize, supported_numbers


def ordered_pages(file, rows):
    match = re.match(r"\d+", file["meta"])
    count = int(match[0]) if match else 0
    check(
        is_deck(file) and 0 < count <= 100, "Select one presentation or PDF with up to 100 pages."
    )
    unit = "Page" if file["name"].lower().endswith(".pdf") else "Slide"
    pages = [[] for _ in range(count)]
    for row in rows:
        match = re.match(r"(?:Slide|Page) (\d+)", row["loc"])
        check(
            match and 1 <= int(match[1]) <= count,
            "Could not verify slide order. Reattach the presentation.",
        )
        pages[int(match[1]) - 1].append(row)
    return count, unit, pages


def note_batches(pages):
    batch = []
    used = 0
    for i, page in enumerate(pages, 1):
        for row in page or [None]:
            n = len(row["text"].encode()) if row else 0
            if batch and (len(batch) == 8 or used + n > 4700):
                yield batch
                batch = []
                used = 0
            batch.append((row, i))
            used += n
    if batch:
        yield batch


async def study_notes(file, rows, question, emit, generate=complete):
    count, unit, pages = ordered_pages(file, rows)
    missing = pages.count([])
    cites = []
    output = []
    fallback = previous = 0
    offline = generate is None

    def append(delta):
        output.append(delta)
        emit({"delta": delta})

    append(f"{file['name']} · {count - missing}/{count} {unit.lower()}s with readable text\n")
    for batch in note_batches(pages):
        emit({"status": f"Preparing notes · {unit} {batch[-1][1]} of {count}"})
        passages = [
            {"id": i, "text": row["text"]}
            for i, (row, _) in enumerate(batch)
            if row and len(row["text"]) > 200 and "AI visual" not in row["loc"]
        ]
        notes = []
        if passages and not offline:
            try:
                reply = await generate(
                    prompts.messages(prompts.NOTES, focus=question[:300], passages=passages)
                )
                if isinstance(reply.get("notes"), list):
                    notes = reply["notes"]
            except MODEL_ERRORS:
                offline = True
        for i, (row, page) in enumerate(batch):
            if page != previous:
                append(
                    f"\n{unit} {page}" + (" · OCR" if row and "OCR" in row["loc"] else "") + "\n"
                )
                previous = page
            if not row:
                append("No readable text. Check the original for diagrams or images.\n")
                continue
            item = next(
                (
                    n
                    for n in notes
                    if isinstance(n, dict) and type(n.get("id")) is int and n["id"] == i
                ),
                {},
            )
            note = normalize(item["note"]) if isinstance(item.get("note"), str) else ""
            quote = normalize(item["quote"]) if isinstance(item.get("quote"), str) else ""
            ok = (
                note
                and len(note) <= 650
                and len(quote) >= 8
                and quote in row["text"]
                and supported_numbers(note, row["text"])
            )
            visual = "AI visual" in row["loc"]
            if not ok and not visual and len(row["text"]) > 200:
                fallback += 1
            cites.append(
                {
                    "name": file["name"],
                    "location": row["loc"],
                    "quote": quote if ok else row["text"],
                }
            )
            points = (
                note if ok else re.sub(r"\s+[•▪●]\s+|(?<=[.!?])\s+(?=[A-Z])", "\n• ", row["text"])
            )
            append(
                ("• Visual interpretation (verify): " if visual else "• ")
                + points
                + f" [{len(cites)}]\n"
            )
    if fallback:
        append(f"\n{fallback} longer passages kept as source extracts for review.")
    return {
        "kind": f"Study notes · {count} {unit.lower()}s",
        "text": "".join(output),
        "cites": cites,
    }


def batches(pages):
    groups = []
    group = []
    used = 0
    for page in pages:
        entries = [{"location": row["loc"], "text": row["text"]} for row in page]
        lengths = [len(prompts.encode(e).encode()) for e in entries]
        size = sum(lengths)
        if group and size <= 11000 and (used + size > 11000 or len(group) + len(entries) > 16):
            groups.append(group)
            group = []
            used = 0
        for entry, n in zip(entries, lengths):
            if group and (used + n > 11000 or len(group) == 16):
                groups.append(group)
                group = []
                used = 0
            group.append(entry)
            used += n
    if group:
        groups.append(group)
    return groups


async def explain_deck(file, rows, question, emit, generate=complete):
    count, unit, pages = ordered_pages(file, rows)
    missing = [str(i) for i, page in enumerate(pages, 1) if not page]
    groups = batches(pages)
    cites = []
    output = []

    def append(delta):
        if delta:
            output.append(delta)
            emit({"delta": delta})

    if not groups:
        return {
            "text": "I couldn't read any text in this file. Reattach it with Scan diagrams to include visual content.",
            "kind": "No readable text",
            "cites": [],
        }
    if missing:
        append(
            "No readable text on "
            + unit.lower()
            + "(s) "
            + ", ".join(missing)
            + ". Check those in the original.\n\n"
        )
    for i, sources in enumerate(groups):
        first, last = (re.search(r"\d+", s["location"])[0] for s in (sources[0], sources[-1]))
        label = unit + (" " + first if first == last else "s " + first + "–" + last)
        emit({"status": f"Explaining {label.lower()} of {count}…"})
        if i:
            append("\n\n")
        if len(groups) > 1:
            append(f"**{label}**\n\n")
        await generate(
            prompts.messages(
                prompts.TUTOR,
                request=question[:1000],
                part=i + 1,
                totalParts=len(groups),
                sources=sources,
            ),
            lambda packet: append(packet.get("delta")),
        )
        cites.extend(
            {"name": file["name"], "location": s["location"], "quote": s["text"]} for s in sources
        )
    return {
        "text": "".join(output),
        "cites": cites,
        "generated": True,
        "kind": f"Explanation · {count - len(missing)}/{count} {unit.lower()}s",
    }
