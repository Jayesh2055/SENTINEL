"""One graph per request. No external tools, shared memory or checkpoints."""

import re
from typing import TypedDict

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langgraph.graph import END, START, StateGraph

from . import prompts
from .ollama import MODEL_ERRORS, complete, embeddings
from .router import follows_document, references_file, scoped
from .search import evidence, rank, supported_numbers

INSUFFICIENT = "I couldn’t find enough evidence in the selected files. Try a more specific question or check the page, slide or scan."


class LocalRetriever(BaseRetriever):
    rows: list[dict]
    vector: list[float] | None
    overview: bool

    def _get_relevant_documents(self, query, *, run_manager):
        return [
            Document(page_content=r["text"], metadata={k: r[k] for k in ("file", "name", "loc")})
            for r in rank(self.rows, query, self.vector, self.overview)
        ]


class State(TypedDict, total=False):
    question: str
    route: str
    hits: list
    verified: list
    approved: bool
    answer: dict


def sources(state):
    return [{k: v for k, v in item.items() if k != "claim"} for item in state["verified"]]


def cited(state):
    approved = state["approved"]
    result = []
    for i, item in enumerate(state["verified"], 1):
        prefix = "Visual interpretation (verify): " if "AI visual" in item["location"] else ""
        content = item["claim"] if approved else "“" + item["quote"] + "”"
        result.append(f"{prefix}{content} [{i}]")
    kind = state["route"] + (" · Checked explanation" if approved else " · Source extracts")
    return {"answer": {"kind": kind, "text": "\n\n".join(result), "cites": sources(state)}}


async def grounded(question, previous, rows, mode, emit, generate=complete, embed=embeddings):
    previous_question = previous[:350] if isinstance(previous, str) else ""
    previous = previous if isinstance(previous, dict) else {}
    turns = previous.get("turns", [])
    last = turns[-1] if turns else None
    context = {"recentConversation": turns} if turns else {"previousQuestion": previous_question}
    follow = not scoped(question) and (
        follows_document(question, previous) or (bool(last) and references_file(question))
    )
    clue = ""
    if follow and last:
        clue = re.sub(
            r"\b(?:page|slide)s?\s*#?\s*\d+",
            "",
            last["question"] + " " + last["answer"],
            flags=re.IGNORECASE,
        )[:550]

    async def retrieve(state):
        query = question + " " + clue if clue else question
        vec = None
        if any(r.get("vec") for r in rows):
            try:
                vec = (await embed([query], query=True))[0]
            except MODEL_ERRORS:
                vec = None
        overview = mode == "compose" or follow or references_file(question)
        docs = await LocalRetriever(rows=rows, vector=vec, overview=overview).ainvoke(query)
        hits = [dict(d.metadata, text=d.page_content) for d in docs]
        cites = previous.get("cites", [])
        if follow and 0 < len(cites) <= 8:
            for cite in cites[:3]:
                key = "file" if cite.get("file") else "name"
                row = next(
                    (
                        r
                        for r in rows
                        if r[key] == cite.get(key)
                        and r["loc"] == cite.get("location")
                        and cite.get("quote", "") in r["text"]
                    ),
                    None,
                )
                if row:
                    hit = {k: row[k] for k in ("file", "name", "loc", "text")}
                    if hit not in hits:
                        hits.insert(1, hit)
        return {"route": "Hybrid search" if vec else "Keyword search", "hits": hits[:9]}

    async def verify(state):
        emit({"status": state["route"] + " · Checking sources"})
        passages = [
            {"id": i, "source": h["name"], "location": h["loc"], "text": h["text"]}
            for i, h in enumerate(state["hits"], 1)
        ]
        instruction = prompts.SELECT
        if mode == "compose":
            instruction += " The user wants to transform the source. Select the facts and passages needed for that task, even if the requested output format is not in the source."
        result = await generate(
            prompts.messages(instruction, question=question, **context, passages=passages)
        )
        return {"verified": evidence(state["hits"], result.get("items"))}

    async def compose(state):
        emit({"status": "Drafting from source excerpts…"})
        cites = sources(state)
        excerpts = [
            {"id": i, "quote": c["quote"], "location": c["location"]}
            for i, c in enumerate(cites, 1)
        ]
        text = await generate(
            prompts.messages(prompts.COMPOSE, question=question, **context, excerpts=excerpts), emit
        )
        return {
            "answer": {
                "text": text,
                "cites": cites,
                "generated": True,
                "kind": "Generated draft · Check against sources",
            }
        }

    async def audit(state):
        emit({"status": "Checking claims against quotations"})
        proposals = [
            {"id": i, "quote": c["quote"], "claim": c["claim"]}
            for i, c in enumerate(state["verified"], 1)
        ]
        if any(
            not p["claim"] or not supported_numbers(p["claim"], p["quote"]) for p in proposals
        ) or any("AI visual" in c["location"] for c in state["verified"]):
            return {"approved": False}
        verdict = await generate(
            prompts.messages(prompts.AUDIT, question=question, **context, proposals=proposals)
        )
        ids = verdict.get("supported")
        return {
            "approved": isinstance(ids, list)
            and all(type(i) is int for i in ids)
            and sorted(ids) == list(range(1, len(proposals) + 1))
        }

    def abstain(state):
        return {
            "answer": {
                "text": INSUFFICIENT,
                "cites": [],
                "kind": state["route"] + " · Insufficient evidence",
            }
        }

    def after_verify(state):
        if not state["verified"]:
            return "abstain"
        return {"compose": "compose", "explain": "audit"}.get(mode, "cite")

    graph = StateGraph(State)
    for node in (retrieve, verify, audit, compose, abstain):
        graph.add_node(node)
    graph.add_node("cite", cited)
    graph.add_edge(START, "retrieve")
    graph.add_conditional_edges(
        "retrieve", lambda s: "verify" if s["hits"] else "abstain", ["verify", "abstain"]
    )
    graph.add_conditional_edges("verify", after_verify, ["abstain", "compose", "audit", "cite"])
    graph.add_edge("audit", "cite")
    for name in ("compose", "cite", "abstain"):
        graph.add_edge(name, END)
    result = await graph.compile().ainvoke({"question": question, "approved": False})
    return result["answer"]
