"""Route requests and retain context only for files that are still selected."""

import re

from .ollama import MODEL_ERRORS
from .prompts import CLASSIFY, messages


def is_deck(file):
    return re.search(r"\.(pptx?|odp|pdf)$", file["name"], re.IGNORECASE)


def scoped(text):
    return re.search(r"\b(?:slides?|pages?)\s*#?\s*\d", text, re.IGNORECASE)


def exact(text):
    return re.search(
        r"\b(?:verbatim|word for word|exact (?:wording|quotes?|lines?|text)|quote (?:the|this|that|from)|source extracts?)\b",
        text,
        re.IGNORECASE,
    )


def wants_notes(text):
    return not scoped(text) and re.search(
        r"\b(?:make|give|prepare|generate|write|create|provide|take|produce)\b.{0,60}\bnotes\b|\b(?:study|revision|lecture|slide.by.slide) notes\b|^notes[.!? ]*$|\bsummari[sz]e (?:this |the |my |entire |whole |all )*(?:pptx?|slides?|presentation|deck|file|pdf)\b",
        text,
        re.IGNORECASE,
    )


def wants_overview(text):
    if scoped(text) or exact(text) or wants_notes(text):
        return False
    q = " ".join(text.split())
    return re.search(
        r"\b(?:explain(?: to me| me)?|walk me through|teach me|break down|help me understand|go through|give me (?:an? )?overview of) (?:(?:this|my|the|these|entire|whole|all|of|attached|uploaded|each|every) )*(?:pptx?|powerpoint|presentation|deck|slides?|pdf|document|file)\b|\bwhat(?:'s| is| are) (?:this|the|these|my) (?:pptx?|presentation|deck|slides?|pdf|file) (?:all )?about\b",
        q,
        re.IGNORECASE,
    )


def coding(text):
    q = text.strip()[:500]
    if re.search(r"\b(?:translate|translation|traducir|anuvad)\b", q, re.IGNORECASE):
        return False
    return re.search(
        r"\b(?:debug|traceback|syntaxerror|typeerror|exception|stack trace|fix (?:this |the |my )?(?:bug|error|code))\b",
        q,
        re.IGNORECASE,
    ) or re.search(
        r"\b(?:code|coding|programming|javascript|typescript|python|sql query|regex)\b|\b(?:function|def)\s+\w+\s*\(|[{][\s\S]*[;][\s\S]*[}]|^\x60{3}",
        q,
        re.IGNORECASE | re.MULTILINE,
    )


def excerpt(text, limit):
    if len(text) <= limit:
        return text
    end = limit // 3
    return text[: limit - end - 3] + " … " + text[-end:]


def document_context(history, ids):
    turns = []
    last = {}
    cites = []
    for pos in range(len(history) - 2, -1, -2):
        user, answer = history[pos : pos + 2]
        if (
            user["role"] != "user"
            or answer["role"] != "assistant"
            or any(f["id"] not in ids for f in user.get("files", []))
        ):
            continue
        if pos == len(history) - 2:
            last = user
        if not user.get("files"):
            continue
        if not turns:
            cites = answer.get("cites", [])
        turns.insert(
            0,
            {
                "question": excerpt(user["text"], 320),
                "answer": excerpt(answer["text"], 400 if turns else 1400),
            },
        )
        if len(turns) == 3:
            break
    return {**last, "turns": turns, "cites": cites}


def references_file(text, files=()):
    return bool(
        scoped(text)
        or any(f.get("name") and f["name"].lower() in text.lower() for f in files)
        or re.search(
            r"\b(?:attached|uploaded|selected|above|previous|earlier|shared|this|these|my|the|that|those)\s+(?:photos?|pictures?|images?|screenshots?|documents?|files?|pptx?|slides?|deck|presentation|pdfs?|attachments?|report)\b|\b(?:pdfs?|files?|documents?|pptx?|slides?|photos?|attachments?)\s+(?:(?:that |which )?(?:i|we|you) |above|earlier|uploaded|attached|shared|provided|from before)|\b(?:based on|refer to|according to|from|in|using|use)\s+(?:(?:the|my|that|this|your) )?(?:pdf|pptx?|above|attachment|document|slides?|file)\b",
            text,
            re.IGNORECASE,
        )
    )


def follows_document(text, previous):
    if not previous.get("files"):
        return False
    if re.search(
        r"\b(?:above|earlier answer|previous (?:answer|message|response|point)|that (?:point|part|example)|you (?:said|mentioned|explained)|its|those|these|them|their|his|her|he|she|him|the (?:first|second|third|last|next) (?:one|part|point|example))\b|^(?:and\b|why(?:\s+so)?[.?! ]*$|how so\b|what about\b|how about\b|continue\b|go on\b|elaborate\b|tell me more\b|give (?:me )?(?:an? |more )?examples?\b)|\b(?:explain|simplify|rewrite|make|describe|expand|translate|summari[sz]e|turn|about|in|from|does|did|are|would|can|do|of|on|by) (?:it|this|that|they)\b",
        text,
        re.IGNORECASE,
    ):
        return True
    if not previous.get("turns") or not re.search(
        r"^(?:what|which|how|when|where|who|explain|describe|compare|define|tell me)\b",
        text,
        re.IGNORECASE,
    ):
        return False
    last = previous["turns"][-1]
    vocabulary = set(re.findall(r"[^\W_]+", (last["question"] + " " + last["answer"]).lower()))
    return any(
        (len(w) > 4 or re.match(r"^[A-Z]{2,}$", w))
        and not re.match(
            r"^(?:which|where|about|explain|compare|define|describe|would|could|please|there|their|other|simple|meaning|difference|between)$",
            w,
            re.IGNORECASE,
        )
        and w.lower() in vocabulary
        for w in re.findall(r"[^\W_]+", text)
    )


def inline_task(question, files):
    parts = re.split(r"[:\n]", question, maxsplit=1)
    if len(parts) < 2 or not 1 <= len(parts[0]) <= 240 or not parts[1].strip():
        return False
    return (
        re.search(
            r"\b(?:translate|rewrite|summari[sz]e|paraphrase|rephrase|proofread|correct|shorten|polish|debug|fix (?:this|my) (?:code|error)|make (?:this|it) (?:sound |more |less )*(?:formal|polite|professional|casual|concise|friendly|clearer))\b",
            parts[0],
            re.IGNORECASE,
        )
        and not re.search(
            r"\b(?:sources?|attached|upload(?:ed)?|files?|documents?|slides?|photos?|images?|pdf|pptx?|deck|presentation|pages?)\b",
            parts[0],
            re.IGNORECASE,
        )
        and not re.search(
            r"\b(?:according to|based on|using|refer to|compare (?:it |this )?with)\b",
            question,
            re.IGNORECASE,
        )
        and not references_file(parts[0], files)
    )


async def resolve_mode(question, files, previous, emit, classify):
    if not files or inline_task(question, files):
        return "chat"
    photos = len(files) <= 2 and all(f.get("visual") for f in files)
    deck = len(files) == 1 and is_deck(files[0]) and not scoped(question)
    if re.search(
        r"^(?:please\s+)?(?:ignore|skip|don't use|do not use) (?:all |any |the |my |these |selected |attached )*(?:attachments?|files?|documents?|photos?)\b",
        question,
        re.IGNORECASE,
    ):
        return "chat"
    if (
        previous.get("text")
        and not previous.get("files")
        and re.search(
            r"^(?:please )?(?:make (?:it|that|this) (?:more |less )?(?:casual|formal|professional|shorter|longer|clearer|simpler|concise)|try again|continue|go on|keep going)[.?! ]*$",
            question,
            re.IGNORECASE,
        )
    ):
        return "chat"
    if deck and wants_overview(question):
        return "overview"
    follow = follows_document(question, previous)
    if (
        follow
        and not photos
        and not scoped(question)
        and not exact(question)
        and re.search(
            r"\b(?:simplify|rephrase|rewrite|translate|shorter|simpler|bullet points?|in simple words|in (?:a )?table|quiz|flashcards?|summari[sz]e (?:that|it|the above))\b",
            question,
            re.IGNORECASE,
        )
    ):
        return "compose"
    if (
        deck
        and wants_notes(question)
        and re.search(
            r"^(?:please )?(?:make (?:study )?notes(?: for every slide(?:, including visual details)?)?|notes|summari[sz]e (?:this |my |the )?(?:pptx?|presentation|deck|slides|pdf))[.?! ]*$",
            question,
            re.IGNORECASE,
        )
    ):
        return "notes"
    if not photos and re.search(
        r"^(?:please )?(?:quote|extract (?:the )?(?:exact |original )?text)\b",
        question,
        re.IGNORECASE,
    ):
        return "extract"
    allowed = ["vision", "chat", "extract"] if photos else ["explain", "chat", "extract", "compose"]
    if deck:
        allowed += ["notes", "overview"]
    payload = messages(
        CLASSIFY,
        question=question,
        previousQuestion=previous.get("text", "")[:350],
        previousUsedFiles=bool(previous.get("files")),
        recentFileTurns=[
            {"question": t["question"], "answer": t["answer"][:450]}
            for t in previous.get("turns", [])[-2:]
        ],
        sources=[f["name"][:120] for f in files],
        allowed=allowed,
    )
    emit({"status": "Understanding your request…"})
    fallback = "vision" if photos else "extract" if exact(question) else "explain"
    if classify is None:
        return fallback
    try:
        reply = await classify(payload, limit=40)
        mode = reply.get("mode")
        if mode not in allowed or reply.get("requiresFiles") is not (mode != "chat"):
            return fallback
    except MODEL_ERRORS:
        return fallback
    if mode == "chat" and (references_file(question, files) or follow):
        return fallback
    return mode
