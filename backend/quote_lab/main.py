import os
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .extractor import Extractor
from .models import Approval, DetailsInput, Draft, EnquiryInput, RevisionInput
from .ollama import ModelServiceError, configured_extractor
from .store import QuoteStore, ReviewError

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"


def create_app(database_path: Path | None = None, *, extractor: Extractor | None = None) -> FastAPI:
    store = QuoteStore(
        database_path or Path(os.getenv("QUOTE_DB_PATH", ROOT / ".data" / "quotes.sqlite3")),
        extractor if extractor is not None else configured_extractor(),
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        store.initialize()
        yield

    app = FastAPI(title="Quote Review Lab", lifespan=lifespan)

    @app.exception_handler(ReviewError)
    @app.exception_handler(ModelServiceError)
    async def review_error(_request: Request, error: ReviewError | ModelServiceError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=error.status)

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/enquiries", status_code=201)
    def create_draft(payload: EnquiryInput) -> Draft:
        return store.create_draft(payload.enquiry)

    @app.put("/api/drafts/{draft_id}/details")
    def price_draft(draft_id: UUID, payload: DetailsInput) -> Draft:
        return store.price_draft(str(draft_id), payload)

    @app.post("/api/drafts/{draft_id}/approve", status_code=201)
    def approve_draft(draft_id: UUID, payload: RevisionInput, response: Response) -> Approval:
        approval, created = store.approve_draft(str(draft_id), payload.revision)
        if not created:
            response.status_code = 200
        return approval

    @app.get("/api/quotes/{quote_id}")
    def read_quote(quote_id: UUID) -> Approval:
        return store.get_quote(str(quote_id))

    app.mount("/assets", StaticFiles(directory=DIST / "assets", check_dir=False), name="assets")

    @app.get("/", response_class=FileResponse, include_in_schema=False)
    @app.get("/quotes/{quote_id}/print", response_class=FileResponse, include_in_schema=False)
    def frontend(quote_id: UUID | None = None) -> FileResponse:
        index = DIST / "index.html"
        if not index.is_file():
            raise HTTPException(503, "Build the frontend first with npm --prefix frontend run build.")
        return FileResponse(index)

    return app


app = create_app()
