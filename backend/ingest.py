import struct
from uuid import uuid4

from database import storage as db

from . import prompts
from .config import FORMATS, check, now
from .ollama import MODEL_ERRORS, catalog, embeddings, generator_for, pick_model
from .reader import parse_file
from .router import is_deck
from .search import normalize, split


async def scan_pages(pages, previews, scan, progress):
    indexed = []
    scanned = failed = 0
    seen = {}
    for i, page in enumerate(pages):
        indexed.append(page)
        progress(f"Scanning visuals · {i + 1} of {len(pages)}")
        image = previews[i]
        if not image:
            failed += 1
            continue
        try:
            if image not in seen:
                reply = await scan(
                    [
                        {"role": "system", "content": prompts.SCAN},
                        {"role": "user", "content": "Analyze this page.", "images": [image]},
                    ]
                )
                seen[image] = normalize(reply["description"])[:1000]
            description = seen[image]
            if description:
                indexed.append(
                    (page[0].split(" ·")[0] + " · AI visual interpretation", description)
                )
            scanned += 1
        except MODEL_ERRORS:
            failed += 1
    progress("Indexing text and visual descriptions…")
    return indexed, f" · {scanned} visually scanned" + (
        f" · {failed} scans failed" if failed else ""
    )


async def ingest(chat, name, buf, user_id, progress=None, preferences=None):
    ext = name.split(".")[-1].lower()
    check(ext in FORMATS and buf, "Unsupported format or empty file.")
    check(len(await db.files_for(chat)) < 8, "You can add up to eight files per chat.")
    deep = progress is not None
    check(not deep or is_deck({"name": name}), "Select a presentation or PDF for visual scanning.")
    library = await catalog()
    scan = generator_for(pick_model(library, "vision", preferences)) if deep else None
    result = await parse_file(buf, ext, deep)
    pages, photo = result["pages"], result.get("photo")
    indexed, scan_meta = (
        await scan_pages(pages, result["previews"], scan, progress) if deep else (pages, "")
    )
    chunks = split(indexed)
    check(chunks or photo, "No readable text. Try exporting as PDF or attach a photo.")
    total = await db.one(
        "SELECT COUNT(*) n FROM chunks c JOIN files f ON f.id=c.file WHERE f.chat=%s", chat
    )
    check(
        total["n"] + len(chunks) <= 1800,
        "This chat has enough material. Split the file or start another chat.",
    )
    vectors = []
    if chunks and library["embedReady"]:
        try:
            vectors = await embeddings([c["text"] for c in chunks])
        except MODEL_ERRORS:
            vectors = []  # Offline and text-only installations still support keyword search.
    key = str(uuid4())
    blanks = sum(not page[1].strip() for page in pages)
    meta = "Photo" if photo else f"{len(pages)} section" + ("s" if len(pages) != 1 else "")
    meta += scan_meta + (f" · {blanks} without text" if blanks else "")
    meta += " · Hybrid" if vectors else " · Keyword only" if chunks else " · Vision only"
    async with db.transaction() as execute:
        await execute(
            "INSERT INTO files(id,chat,name,photo,meta) VALUES(%s,%s,%s,%s,%s)",
            key,
            chat,
            name,
            photo or None,
            meta,
        )
        for i, c in enumerate(chunks):
            vec = struct.pack(f"<{len(vectors[i])}f", *vectors[i]) if vectors else None
            await execute(
                "INSERT INTO chunks(file,loc,body,vec) VALUES(%s,%s,%s,%s)",
                key,
                c["loc"],
                c["text"],
                vec,
            )
        await execute("UPDATE chats SET updated=%s WHERE id=%s", now(), chat)
    return {**await db.view(chat, user_id), "added": key}
