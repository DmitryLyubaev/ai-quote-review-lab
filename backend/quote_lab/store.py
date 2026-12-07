import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from .extractor import Extractor, extract_enquiry
from .models import Approval, Catalogue, DetailsInput, Draft, Extraction, Quote
from .pricing import PACKAGING_CATALOGUE, calculate_quote


class ReviewError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status


class QuoteStore:
    def __init__(self, path: Path, extractor: Extractor = extract_enquiry) -> None:
        self.path = path
        self.extractor = extractor

    @contextmanager
    def connection(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                if write:
                    connection.execute("BEGIN IMMEDIATE")
                yield connection

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as connection:
            connection.executescript("""
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS catalogues (
                    version TEXT PRIMARY KEY, definition TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS drafts (
                    id TEXT PRIMARY KEY,
                    enquiry TEXT NOT NULL,
                    extraction TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 0,
                    catalogue_version TEXT NOT NULL REFERENCES catalogues(version),
                    quote TEXT
                );
                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    draft_id TEXT UNIQUE NOT NULL REFERENCES drafts(id),
                    snapshot TEXT NOT NULL
                );
            """)
            connection.execute(
                "INSERT OR IGNORE INTO catalogues VALUES (?, ?)",
                (PACKAGING_CATALOGUE.version, PACKAGING_CATALOGUE.model_dump_json()),
            )

    def create_draft(self, enquiry: str) -> Draft:
        with self.connection() as connection:
            catalogue = read_catalogue(connection, PACKAGING_CATALOGUE.version)
        draft = Draft(
            id=str(uuid4()), enquiry=enquiry, extraction=self.extractor(enquiry, catalogue),
            revision=0, catalogue_version=catalogue.version,
        )
        with self.connection(write=True) as connection:
            connection.execute(
                "INSERT INTO drafts (id, enquiry, extraction, catalogue_version) VALUES (?, ?, ?, ?)",
                (draft.id, draft.enquiry, draft.extraction.model_dump_json(), draft.catalogue_version),
            )
        return draft

    def price_draft(self, draft_id: str, details: DetailsInput) -> Draft:
        with self.connection(write=True) as connection:
            draft = read_draft(connection, draft_id)
            if read_approval(connection, "draft_id", draft_id):
                raise ReviewError(409, "This quote has already been approved.")
            check_revision(draft, details.revision)

            selections = {selection.line_id: selection for selection in details.lines}
            if len(selections) != len(details.lines) or selections.keys() != {
                line.line_id for line in draft.extraction.lines
            }:
                raise ReviewError(422, "Confirm a product and quantity for each line.")
            for line in draft.extraction.lines:
                if selections[line.line_id].sku not in {item.sku for item in line.candidates}:
                    raise ReviewError(422, f"Choose a listed catalogue product for line {line.line_id}.")

            catalogue = read_catalogue(connection, draft.catalogue_version)
            quote = calculate_quote(catalogue, [selections[line.line_id] for line in draft.extraction.lines])
            draft.revision += 1
            draft.quote = quote
            connection.execute(
                "UPDATE drafts SET revision = ?, quote = ? WHERE id = ?",
                (draft.revision, quote.model_dump_json(), draft_id),
            )
            return draft

    def approve_draft(self, draft_id: str, revision: int) -> tuple[Approval, bool]:
        with self.connection(write=True) as connection:
            draft = read_draft(connection, draft_id)
            check_revision(draft, revision)
            existing = read_approval(connection, "draft_id", draft_id)
            if existing:
                return existing, False
            if draft.quote is None:
                raise ReviewError(409, "Resolve the questions and confirm details before approval.")

            approval = Approval(
                id=str(uuid4()), draft_id=draft.id, draft_revision=draft.revision,
                approved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                quote=draft.quote,
            )
            connection.execute(
                "INSERT INTO approvals (id, draft_id, snapshot) VALUES (?, ?, ?)",
                (approval.id, draft.id, approval.model_dump_json()),
            )
            return approval, True

    def get_quote(self, quote_id: str) -> Approval:
        with self.connection() as connection:
            approval = read_approval(connection, "id", quote_id)
            if approval is None:
                raise ReviewError(404, "Approved quote was not found.")
            return approval


def check_revision(draft: Draft, revision: int) -> None:
    if draft.revision != revision:
        raise ReviewError(409, "This draft revision is out of date.")


def read_catalogue(connection: sqlite3.Connection, version: str) -> Catalogue:
    row = connection.execute("SELECT definition FROM catalogues WHERE version = ?", (version,)).fetchone()
    if row is None:
        raise ReviewError(409, "The draft catalogue version is unavailable.")
    return Catalogue.model_validate_json(row["definition"])


def read_draft(connection: sqlite3.Connection, draft_id: str) -> Draft:
    row = connection.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
    if row is None:
        raise ReviewError(404, "Draft quote was not found.")
    return Draft(
        id=row["id"], enquiry=row["enquiry"], revision=row["revision"],
        catalogue_version=row["catalogue_version"],
        extraction=Extraction.model_validate_json(row["extraction"]),
        quote=Quote.model_validate_json(row["quote"]) if row["quote"] else None,
    )


def read_approval(
    connection: sqlite3.Connection, column: Literal["id", "draft_id"], value: str
) -> Approval | None:
    query = (
        "SELECT snapshot FROM approvals WHERE draft_id = ?" if column == "draft_id"
        else "SELECT snapshot FROM approvals WHERE id = ?"
    )
    row = connection.execute(query, (value,)).fetchone()
    return Approval.model_validate_json(row["snapshot"]) if row else None
