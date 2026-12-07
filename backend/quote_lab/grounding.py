import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from .models import Extraction, Quantity, Question, Span, SuggestedLine

Text = Annotated[str, Field(min_length=1, max_length=6000)]


class Proposal(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    source_text: Text
    product_evidence: Text
    sku: Annotated[str, Field(min_length=1, max_length=40)] | None
    quantity: Quantity | None
    quantity_evidence: Text | None


SMALL = {
    word: value for value, word in enumerate(
        ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
         "fifteen sixteen seventeen eighteen nineteen").split(), start=1,
    )
}
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
UNITS = "|".join(word for word, value in SMALL.items() if value < 10)
WRITTEN = re.compile(
    rf"(?<![\w-])((?:{'|'.join(TENS)})(?:[ -](?:{UNITS}))?|{'|'.join(SMALL)})[ \t]+\Z",
    re.IGNORECASE,
)
NUMBER_WORDS = "|".join((*SMALL, *TENS))
INEXACT_PREFIX = re.compile(
    rf"\b(?:(?:hundred|thousand|million)(?:[ \t]+and)?"
    rf"|(?:no|not|don't|exclude|omit|skip)(?:[ \t]+(?:quote|include|supply))?"
    rf"|point|minus|negative|about|around|approximately|between"
    rf"|at[ \t]+(?:least|most)|up[ \t]+to|(?:more|less)[ \t]+than"
    rf"|(?:[0-9]+(?:[.,][0-9]+)?|{NUMBER_WORDS})[ \t]+(?:and|to|or|point))[ \t-]*\Z",
    re.IGNORECASE,
)


def written_quantity(enquiry: str, product: Span) -> tuple[int, Span] | None:
    match = WRITTEN.search(enquiry[:product.start])
    if not match:
        return None
    if re.match(r"^[ \t]*[x×]", enquiry[product.end:], re.IGNORECASE):
        return None
    words = re.split(r"[ -]", match.group(1).lower())
    number = TENS.get(words[0], SMALL.get(words[0], 0))
    if len(words) > 1:
        number += SMALL[words[1]]
    return number, Span(kind="quantity", start=match.start(1), end=match.end(1), text=match.group(1))


def ground_proposals(
    enquiry: str, baseline: Extraction, proposals: list[Proposal], model: str
) -> Extraction:
    products = {
        line.line_id: span for line in baseline.lines
        for span in line.evidence if span.kind == "product"
    }
    located: dict[int, list[tuple[Proposal, int]]] = {}
    for proposal in proposals:
        start = enquiry.find(proposal.source_text)
        if start < 0 or enquiry.find(proposal.source_text, start + 1) >= 0:
            continue
        end = start + len(proposal.source_text)
        covered = [key for key, span in products.items() if start <= span.start < span.end <= end]
        if len(covered) == 1 and products[covered[0]].text == proposal.product_evidence:
            located.setdefault(covered[0], []).append((proposal, start))

    lines = [
        validate_line(enquiry, line, products.get(line.line_id), located.get(line.line_id, []))
        for line in baseline.lines
    ]
    return Extraction(lines=lines, discount_mentions=baseline.discount_mentions, source="ollama", model=model)


def validate_line(
    enquiry: str, line: SuggestedLine, product: Span | None, located: list[tuple[Proposal, int]],
) -> SuggestedLine:
    if not product:
        return line

    sku = None
    quantity = None
    evidence = [product]
    questions = [question for question in line.questions if question.code != "missing_quantity"]
    if len(located) == 1:
        proposal, start = located[0]
        if proposal.sku == line.sku:
            sku = line.sku
        fixture_span = next((span for span in line.evidence if span.kind == "quantity"), None)
        source = (
            (line.quantity, fixture_span) if fixture_span else written_quantity(enquiry, product)
        )
        if source:
            value, span = source
            if (
                value == proposal.quantity and span.text == proposal.quantity_evidence
                and start <= span.start < span.end <= start + len(proposal.source_text)
                and not INEXACT_PREFIX.search(enquiry[:span.start])
            ):
                quantity = value
                evidence.append(span)

    if sku is None and not questions:
        questions.append(Question(
            code="unknown_product", question=f"Which catalogue product should I quote for “{product.text}”?"
        ))
    if quantity is None:
        questions.append(Question(code="missing_quantity", question=f"How many {product.text.lower()} should I quote?"))

    return line.model_copy(update={
        "sku": sku, "quantity": quantity, "evidence": sorted(evidence, key=lambda span: span.start),
        "questions": questions,
    })
