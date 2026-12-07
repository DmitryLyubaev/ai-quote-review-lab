from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Quantity = Annotated[int, Field(strict=True, ge=1, le=9999)]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EnquiryInput(RequestModel):
    enquiry: str = Field(min_length=1, max_length=6000)

    @field_validator("enquiry")
    @classmethod
    def require_words(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Paste a packaging enquiry.")
        return value


class RevisionInput(RequestModel):
    revision: int = Field(strict=True, ge=0)


class LineSelection(RequestModel):
    line_id: int = Field(strict=True, ge=1)
    sku: str
    quantity: Quantity


class DetailsInput(RevisionInput):
    lines: list[LineSelection] = Field(min_length=1)


class Span(BaseModel):
    kind: Literal["product", "quantity", "discount"]
    start: int
    end: int
    text: str


class ProductChoice(BaseModel):
    sku: str
    name: str


class Question(BaseModel):
    code: Literal["missing_quantity", "ambiguous_product", "unknown_product"]
    question: str


class SuggestedLine(BaseModel):
    line_id: int
    sku: str | None
    quantity: int | None
    candidates: list[ProductChoice]
    evidence: list[Span]
    questions: list[Question]


class Extraction(BaseModel):
    lines: list[SuggestedLine]
    discount_mentions: list[Span]
    source: Literal["fixture", "ollama"] = "fixture"
    model: str | None = None


class Product(ProductChoice):
    unit_price_cents: int


class Catalogue(BaseModel):
    version: str
    products: list[Product]
    volume_minimum: int
    discount_percent: int
    discount_skus: list[str]
    tax_percent: int


class QuoteLine(Product):
    quantity: int
    subtotal_cents: int
    discount_cents: int
    net_cents: int


class Quote(BaseModel):
    catalogue_version: str
    lines: list[QuoteLine]
    subtotal_cents: int
    discount_cents: int
    net_cents: int
    tax_cents: int
    total_cents: int
    discount_percent: int
    volume_minimum: int
    tax_percent: int


class Draft(BaseModel):
    id: str
    enquiry: str
    extraction: Extraction
    revision: int
    catalogue_version: str
    quote: Quote | None = None


class Approval(BaseModel):
    id: str
    draft_id: str
    draft_revision: int
    approved_at: str
    quote: Quote
