"""The web app. It serves one person, on this machine only."""

import re
import tempfile
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from k_ethical import settings
from k_ethical.answer import Answer, ask
from k_ethical.cases import Cases
from k_ethical.citations import check
from k_ethical.extract import SUPPORTED, extract
from k_ethical.llm import Model
from k_ethical.search import search
from k_ethical.store import Embedder, Passage, Store, cloud_service

STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 30_000_000
_PAGE_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


class Folder(BaseModel):
    folder: str = Field(min_length=1, max_length=4000)


class Query(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    area: Literal["files", "cases"] = "files"
    matters: list[int] | None = None
    ai: bool = True


def create_app(
    embedders: tuple[Embedder, object] | None = None, model: Model | None = None
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    embed_passages, embed_query = embedders or (None, None)
    indexing = threading.Lock()

    @app.middleware("http")
    async def only_this_machine(request: Request, call_next):
        """Refuse requests that another website makes through the user's browser."""
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        if not re.fullmatch(r"(127\.0\.0\.1|localhost)(:\d+)?", host) or (
            origin is not None and origin != f"http://{host}"
        ):
            return JSONResponse({"detail": "This app only answers its own page."}, 403)
        # A page on another site cannot add this header without permission, which we never give.
        if request.method != "GET" and request.headers.get("x-k-ethical") != "1":
            return JSONResponse({"detail": "This app only answers its own page."}, 403)
        # The start page holds no data, so it may be opened from a link. Nothing else may.
        site = request.headers.get("sec-fetch-site", "none")
        if site not in ("same-origin", "none") and request.url.path != "/":
            return JSONResponse({"detail": "This app only answers its own page."}, 403)
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", _PAGE_POLICY)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/api/status")
    def status() -> dict:
        with Store(settings.firm_db()) as store:
            matters = [{"id": i, "name": n, "documents": c} for i, n, c in store.matters()]
            root, problems = store.root(), store.problems()
        coverage = {"cases": 0, "texts": 0}
        if settings.cases_db().exists():
            with Store(settings.cases_db()) as store:
                coverage = Cases(store).coverage()
        return {
            "folder": str(root) if root else None,
            "matters": matters,
            "problems": problems,
            "synced": cloud_service(root) if root else None,
            "coverage": coverage,
            "ai": model is not None,
            "meaning": embed_query is not None,
        }

    @app.post("/api/index")
    def index(request: Folder) -> dict:
        if not indexing.acquire(blocking=False):
            raise HTTPException(409, "The files are already being read.")
        try:
            with Store(settings.firm_db()) as store:
                return asdict(store.index_folder(Path(request.folder), embed_passages))
        except NotADirectoryError as error:
            raise HTTPException(400, str(error)) from error
        finally:
            indexing.release()

    @app.post("/api/ask")
    def answer(query: Query) -> dict:
        in_files = query.area == "files"
        if not in_files and not settings.cases_db().exists():
            raise HTTPException(400, "The Supreme Court data is missing. Run: k-ethical setup")
        with Store(settings.firm_db() if in_files else settings.cases_db()) as store:
            matters = query.matters if in_files else None
            embed = embed_query if in_files else None
            if matters is not None and not set(matters) <= {m[0] for m in store.matters()}:
                raise HTTPException(409, "This matter is no longer in the index. Reload the page.")
            if query.ai:
                result = ask(store, query.text, matters, embed, model)
            else:
                result = Answer(search(store, query.text, matters, 20, embed))
                if not result.passages:
                    result.note = "Nothing matches this search."
            describe = _file if in_files else _case_reader(Cases(store))
            return {
                "note": result.note,
                "used_ai": result.used_ai,
                "passages": [describe(p) for p in result.passages],
                "others": [describe(p) for p in result.others],
            }

    @app.post("/api/check")
    def check_draft(file: UploadFile) -> dict:
        kind = Path(file.filename or "").suffix.lower()
        if kind not in SUPPORTED:
            raise HTTPException(400, "Choose a .docx, .pdf or .txt file.")
        if not settings.cases_db().exists():
            raise HTTPException(400, "The Supreme Court data is missing. Run: k-ethical setup")
        raw = file.file.read(MAX_UPLOAD + 1)
        if len(raw) > MAX_UPLOAD:
            raise HTTPException(400, "This file is larger than 30 MB.")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / f"draft{kind}"
            path.write_bytes(raw)
            draft = extract(path)
        with Store(settings.cases_db()) as store:
            findings = check("\n".join(s.text for s in draft.sections), Cases(store))
        return {
            "findings": [{**asdict(f), "result": f.result.value} for f in findings],
            "problems": draft.problems,
        }

    @app.get("/api/file")
    def open_file(document: str) -> FileResponse:
        """Show one of the firm's files. Only files that are in the index can be opened."""
        with Store(settings.firm_db()) as store:
            root = store.root()
            known = store.db.execute("SELECT 1 FROM documents WHERE path = ?", (document,))
            if root is None or known.fetchone() is None:
                raise HTTPException(404, "This file is not in the index.")
        path = (root / document).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise HTTPException(404, "This file has been moved or deleted. Read the folder again.")
        kind = path.suffix.lower()
        media = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/plain"}.get(kind)
        return FileResponse(
            path,
            media_type=media or "application/octet-stream",
            filename=path.name,
            content_disposition_type="inline" if media else "attachment",
            headers={"Content-Security-Policy": "frame-ancestors 'none'"} if media else None,
        )

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def _file(passage: Passage) -> dict:
    page = re.fullmatch(r"page (\d+)", passage.locator)
    return {
        "title": passage.document.removeprefix(f"{passage.matter}/"),
        "group": passage.matter,
        "place": passage.locator,
        "text": passage.text,
        "document": passage.document,
        "page": int(page.group(1)) if page else None,
    }


def _case_reader(cases: Cases):
    def describe(passage: Passage) -> dict:
        case = cases.by_path(passage.document)
        return {
            "title": case.title if case else passage.document,
            "group": case.citation if case else "",
            "place": passage.locator,
            "text": passage.text,
            "document": None,
            "page": None,
        }

    return describe
