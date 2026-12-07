import re
from collections.abc import Callable

from .models import Catalogue, Extraction, ProductChoice, Question, Span, SuggestedLine

Extractor = Callable[[str, Catalogue], Extraction]

PRODUCT = re.compile(
    r"\b(?:(?P<standard>standard(?: shipping)? cartons?)"
    r"|(?P<heavy>heavy[- ]duty(?: shipping)? cartons?)"
    r"|(?P<tape>(?:rolls? of )?kraft tape(?: rolls?)?)"
    r"|(?P<cartons>(?:shipping )?cartons?|shipping boxes?))\b",
    re.IGNORECASE,
)
BEFORE = re.compile(r"(?<![\w.,$-])([1-9][0-9]{0,3})(?:[ \t]*[x×][ \t]*|[ \t]+)\Z", re.IGNORECASE)
AFTER = re.compile(r"^[ \t]*[x×][ \t]*([1-9][0-9]{0,3})(?![\w-]|[.,][0-9])", re.IGNORECASE)
CURRENCY_PREFIX = re.compile(r"(?:\$|\bAUD)[ \t]*\Z", re.IGNORECASE)
ITEM_CLAUSE = re.compile(
    r"(?:\A|[;\n]|(?<![0-9]),|\band\b)[ \t]*"
    r"(?:(?:please[ \t]+)?(?:quote|need|add)[ \t]+)?"
    r"(?P<quantity>[1-9][0-9]{0,3})[ \t]+"
    r"(?P<product>[a-z][a-z-]*(?:[ \t]+(?!and\b)[a-z][a-z-]*){0,5})",
    re.IGNORECASE,
)
DISCOUNT = re.compile(r"\b(?:discount of \d{1,3}\s*%|\d{1,3}\s*%\s*(?:off|discount)\b)", re.IGNORECASE)
PRODUCT_GROUPS = {
    "standard": ("CTN-STD",),
    "heavy": ("CTN-HEAVY",),
    "tape": ("TAPE-KRAFT",),
    "cartons": ("CTN-STD", "CTN-HEAVY"),
}


def read_quantity(enquiry: str, match: re.Match[str]) -> Span | None:
    leading = BEFORE.search(enquiry[:match.start()])
    if leading and CURRENCY_PREFIX.search(enquiry[:leading.start(1)]):
        leading = None
    trailing = AFTER.match(enquiry[match.end():])
    if leading and trailing and leading.group(1) != trailing.group(1):
        return None
    if trailing:
        start, end = (match.end() + index for index in trailing.span(1))
    elif leading:
        start, end = leading.span(1)
    else:
        return None
    return Span(kind="quantity", start=start, end=end, text=enquiry[start:end])


def unsupported_lines(enquiry: str, matches: list[re.Match[str]], choices: list[ProductChoice]):
    for clause in ITEM_CLAUSE.finditer(enquiry):
        start, end = clause.span("product")
        if any(match.start() < end and start < match.end() for match in matches):
            continue
        number_start, number_end = clause.span("quantity")
        yield SuggestedLine(
            line_id=0,
            sku=None,
            quantity=int(clause.group("quantity")),
            candidates=choices,
            evidence=[
                Span(kind="quantity", start=number_start, end=number_end, text=clause.group("quantity")),
                Span(kind="product", start=start, end=end, text=clause.group("product")),
            ],
            questions=[Question(
                code="unknown_product",
                question=f"Which catalogue product should I quote for “{clause.group('product')}”?",
            )],
        )


def extract_enquiry(enquiry: str, catalogue: Catalogue) -> Extraction:
    choices = {
        product.sku: ProductChoice(sku=product.sku, name=product.name)
        for product in catalogue.products
    }
    lines: list[SuggestedLine] = []
    quantity_ranges: set[tuple[int, int]] = set()
    matches = list(PRODUCT.finditer(enquiry))
    for match in matches:
        candidates = [choices[sku] for sku in PRODUCT_GROUPS[match.lastgroup]]
        product = candidates[0] if len(candidates) == 1 else None
        evidence = [Span(kind="product", start=match.start(), end=match.end(), text=match.group())]
        questions: list[Question] = []
        if not product:
            questions.append(Question(
                code="ambiguous_product",
                question="Which cartons did you mean? Choose standard or heavy-duty.",
            ))

        quantity = read_quantity(enquiry, match)
        if quantity and (quantity.start, quantity.end) not in quantity_ranges:
            evidence.append(quantity)
            quantity_ranges.add((quantity.start, quantity.end))
        else:
            quantity = None
            units = product.name.lower() if product else "cartons"
            questions.append(Question(
                code="missing_quantity", question=f"How many {units} should I quote?"
            ))

        lines.append(SuggestedLine(
            line_id=0,
            sku=product.sku if product else None,
            quantity=int(quantity.text) if quantity else None,
            candidates=candidates,
            evidence=sorted(evidence, key=lambda span: span.start),
            questions=questions,
        ))

    lines.extend(unsupported_lines(enquiry, matches, list(choices.values())))
    lines.sort(key=lambda line: line.evidence[0].start)
    for index, line in enumerate(lines, start=1):
        line.line_id = index

    if not lines:
        lines.append(SuggestedLine(
            line_id=1, sku=None, quantity=None, candidates=list(choices.values()), evidence=[],
            questions=[
                Question(code="unknown_product", question="Which catalogue product should I quote?"),
                Question(code="missing_quantity", question="How many units should I quote?"),
            ],
        ))

    discounts = [
        Span(kind="discount", start=match.start(), end=match.end(), text=match.group())
        for match in DISCOUNT.finditer(enquiry)
    ]
    return Extraction(lines=lines, discount_mentions=discounts)
