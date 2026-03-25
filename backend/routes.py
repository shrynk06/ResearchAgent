import uuid
import time
import re
import json
import logging
from datetime import datetime
from pathlib import Path
import os

from fastapi import APIRouter, HTTPException, Request, status
from dotenv import load_dotenv
from tavily import TavilyClient
from groq import Groq

from models import (
    ResearchRequest,
    AskRequest,
    ResearchResponse,
    Source,
    Session,
    HistoryResponse,
)
from memory import check_novelty, query_memory, save_to_memory

load_dotenv()

logger = logging.getLogger(__name__)

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
tavily = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))

router = APIRouter(prefix="/api/v1")

MODEL_FAST  = "llama-3.1-8b-instant"
MODEL_SMART = "llama-3.3-70b-versatile"

MAX_SESSIONS  = 50
SESSIONS_FILE = Path(os.getenv("SESSIONS_FILE", "./sessions.json"))


# Not immune to server restart

def _load_sessions() -> dict:
    try:
        if SESSIONS_FILE.exists():
            return json.loads(SESSIONS_FILE.read_text())
    except Exception:
        logger.exception("Failed to load sessions file; starting fresh")
    return {}


def _save_sessions(sessions: dict) -> None:
    try:
        SESSIONS_FILE.write_text(json.dumps(sessions, indent=2))
    except Exception:
        logger.exception("Failed to persist sessions file")


def _add_session(session_id: str, data: dict) -> None:
    sessions = _load_sessions()
    sessions[session_id] = data

    # Evict oldest entries beyond the cap
    if len(sessions) > MAX_SESSIONS:
        sorted_ids = sorted(sessions, key=lambda k: sessions[k]["timestamp"])
        for old_id in sorted_ids[:len(sessions) - MAX_SESSIONS]:
            del sessions[old_id]

    _save_sessions(sessions)



_WEB_KEYWORDS = [
    "today", "tonight", "yesterday", "this week", "right now",
    "latest", "recent", "current", "now", "just announced",
    "2024", "2025", "2026",
    "price", "stock", "weather", "score", "standings", "forecast",
    "news", "what happened", "who won", "election", "announced",
    "release", "launched", "update", "version", "breaking",
]

def _needs_web_heuristic(question: str) -> bool:
    q = question.lower()
    return any(k in q for k in _WEB_KEYWORDS)


def _needs_web_llm(question: str) -> bool:
    """
    Asks the LLM whether this question requires live web data.
    Uses max_tokens=5 — we only need one word back, so this is near-free.
    """
    response = client.chat.completions.create(
        model=MODEL_FAST,
        max_tokens=5,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a routing assistant. Classify whether a question "
                    "requires up-to-date information from the web, or can be "
                    "answered from general training knowledge.\n\n"
                    "Reply with exactly one word: WEB or STATIC.\n\n"
                    "WEB: current events, prices, recent product releases, live "
                    "data, news, sports scores, stock prices, anything that "
                    "changes over time.\n"
                    "STATIC: definitions, concepts, history, how-things-work, "
                    "math, science fundamentals, coding questions, anything "
                    "stable and well-established."
                ),
            },
            {"role": "user", "content": question},
        ],
    )
    verdict = response.choices[0].message.content.strip().upper()
    return "WEB" in verdict



def _synthesize_from_memory(question: str, results: list) -> str:
    MAX_RESULTS = 5
    if len(results) > MAX_RESULTS:
        logger.warning(
            "Memory synthesis: trimming %d results to %d for question: %r",
            len(results), MAX_RESULTS, question[:80],
        )
        results = results[-MAX_RESULTS:]

    context = "\n\n".join(f"[{r['topic']}]\n{r['content']}" for r in results)

    response = client.chat.completions.create(
        model=MODEL_FAST,
        messages=[
            {"role": "system", "content": "Answer ONLY using provided memory context."},
            {"role": "user", "content": f"{question}\n\nMemory:\n{context}"},
        ],
    )
    return response.choices[0].message.content



@router.get("/health", status_code=status.HTTP_200_OK)
async def health_check(request: Request):
    return {
        "status": "ONLINE",
        "timestamp": datetime.now().isoformat(),
        "active_sessions": len(_load_sessions()),
        "max_sessions": MAX_SESSIONS,
    }



@router.post("/research", response_model=ResearchResponse)
async def research(req: ResearchRequest):
    question = req.question.strip()

    if len(question) < 10:
        raise HTTPException(status_code=422, detail="Query too short.")

    session_id = str(uuid.uuid4())

    # ── 1. Memory check ───────────────────────────────────────────────────────
    is_novel, existing = check_novelty(question)

    if not is_novel:
        logger.info("Research: memory hit for %r", question[:80])
        report    = _synthesize_from_memory(question, existing)
        sources   = []
        from_type = "memory"

    else:
        logger.info("Research: novel question %r", question[:80])

        if _needs_web_heuristic(question):
            use_web = True
            logger.info("Router: heuristic → WEB")
        else:
            use_web = _needs_web_llm(question)
            logger.info("Router: LLM → %s", "WEB" if use_web else "STATIC")

        if use_web:
            try:
                search = tavily.search(query=question, max_results=5)
            except Exception as exc:
                logger.error("Tavily search failed: %s", exc)
                raise HTTPException(
                    status_code=503,
                    detail="Search service unavailable. Please try again shortly.",
                ) from exc

            context = "\n\n".join(r["content"] for r in search["results"])

            response = client.chat.completions.create(
                model=MODEL_FAST,
                messages=[
                    {"role": "system", "content": "You are a research assistant."},
                    {"role": "user", "content": f"{question}\n\nContext:\n{context}"},
                ],
            )

            report    = response.choices[0].message.content
            sources   = [{"title": r["title"], "url": r["url"]} for r in search["results"]]
            from_type = "web"

        else:
            response = client.chat.completions.create(
                model=MODEL_FAST,
                messages=[
                    {"role": "system", "content": "You are a research assistant."},
                    {"role": "user", "content": question},
                ],
            )

            report    = response.choices[0].message.content
            sources   = []
            from_type = "llm"

        save_to_memory(topic=question, content=report)

    _add_session(session_id, {
        "session_id": session_id,
        "question":   question,
        "report":     report,
        "sources":    sources,
        "timestamp":  time.time(),
        "from_type":  from_type,
    })

    return ResearchResponse(
        report=report,
        sources=[Source(**s) for s in sources],
        session_id=session_id,
        from_memory=(from_type == "memory"),
    )



@router.post("/ask", response_model=ResearchResponse)
async def ask(req: AskRequest):
    question = req.question.strip()
    results  = query_memory(question)

    if not results:
        raise HTTPException(
            status_code=404,
            detail="No memory found for that topic. Use /research first.",
        )

    report     = _synthesize_from_memory(question, results)
    session_id = str(uuid.uuid4())

    _add_session(session_id, {
        "session_id": session_id,
        "question":   question,
        "report":     report,
        "sources":    [],
        "timestamp":  time.time(),
        "from_type":  "memory",
    })

    return ResearchResponse(
        report=report,
        sources=[],
        session_id=session_id,
        from_memory=True,
    )



@router.get("/history", response_model=HistoryResponse)
def history():
    sessions = _load_sessions()
    sorted_sessions = sorted(
        sessions.values(),
        key=lambda s: s["timestamp"],
        reverse=True,
    )
    return HistoryResponse(
        sessions=[
            Session(
                session_id=s["session_id"],
                question=s["question"],
                timestamp=str(s["timestamp"]),
            )
            for s in sorted_sessions
        ]
    )



@router.get("/report/{session_id}")
def get_report(session_id: str):
    session = _load_sessions().get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    return ResearchResponse(
        report=session["report"],
        sources=[Source(**s) for s in session["sources"]],
        session_id=session_id,
        from_memory=True,
    )


# ── PDF export ────────────────────────────────────────────────────────────────

_MD_CLEANUP = re.compile(
    r"""
    \*\*(?P<bold>[^*]+)\*\*        # **bold**   → keep inner text
    |__(?P<ul>[^_]+)__             # __bold__   → keep inner text
    |\*(?P<em>[^*]+)\*             # *italic*   → keep inner text
    |_(?P<ui>[^_]+)_               # _italic_   → keep inner text
    |`{1,3}(?P<code>[^`]+)`{1,3}  # `code`     → keep inner text
    |^#{1,6}\s*                    # headings   → strip hashes
    |^-{3,}\s*$                    # hr         → remove
    |\[([^\]]+)\]\([^)]+\)         # [text](url)→ keep display text
    """,
    re.VERBOSE | re.MULTILINE,
)


def _md_to_plain(text: str) -> str:
    def _replacer(m: re.Match) -> str:
        for name in ("bold", "ul", "em", "ui", "code"):
            v = m.group(name)
            if v is not None:
                return v
        if m.group(6):
            return m.group(6)
        return ""
    return _MD_CLEANUP.sub(_replacer, text)


@router.get("/report/{session_id}/pdf")
def export_pdf(session_id: str):
    from fastapi.responses import Response
    from fpdf import FPDF

    session = _load_sessions().get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    pdf = FPDF()
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Research Report", ln=True)
    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 10, "Question:", ln=True)
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(0, 8, session["question"])
    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 10, "Report:", ln=True)
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(0, 7, _md_to_plain(session["report"]))

    pdf_bytes = pdf.output(dest="S").encode("latin-1")

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=report-{session_id[:8]}.pdf"
        },
    )