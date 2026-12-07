import json
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path
from typing import TypedDict

from .extractor import extract_enquiry
from .models import Extraction
from .pricing import PACKAGING_CATALOGUE

FIXTURES = Path(__file__).resolve().parents[2] / "evaluation" / "enquiries.json"


class ExpectedLine(TypedDict):
    sku: str | None
    quantity: int | None


class EnquiryCase(TypedDict):
    id: str
    enquiry: str
    lines: list[ExpectedLine]
    ambiguous: bool


@dataclass(frozen=True)
class CaseScore:
    case_id: str
    fields: int
    products_correct: int
    quantities_correct: int
    expected_ambiguity: bool
    flagged: bool

    def row(self) -> str:
        return (
            f"| {self.case_id} | {self.products_correct}/{self.fields} | "
            f"{self.quantities_correct}/{self.fields} | "
            f"{'Yes' if self.expected_ambiguity else 'No'} | {'Yes' if self.flagged else 'No'} |"
        )


def load_cases() -> list[EnquiryCase]:
    return json.loads(FIXTURES.read_text(encoding="utf-8"))


def score_case(case: EnquiryCase, extraction: Extraction | None) -> CaseScore:
    lines = extraction.lines if extraction else []
    pairs = list(zip_longest(case["lines"], lines))
    return CaseScore(
        case_id=case["id"],
        fields=len(pairs),
        products_correct=sum(
            expected is not None and line is not None and expected["sku"] == line.sku
            for expected, line in pairs
        ),
        quantities_correct=sum(
            expected is not None and line is not None and expected["quantity"] == line.quantity
            for expected, line in pairs
        ),
        expected_ambiguity=case["ambiguous"],
        flagged=any(
            question.code == "ambiguous_product" for line in lines for question in line.questions
        ),
    )


def metric_rows(scores: list[CaseScore]) -> list[str]:
    field_count = sum(score.fields for score in scores)
    sku_correct = sum(score.products_correct for score in scores)
    quantity_correct = sum(score.quantities_correct for score in scores)
    ambiguous_count = sum(score.expected_ambiguity for score in scores)
    flagged = sum(score.flagged and score.expected_ambiguity for score in scores)
    false_flags = sum(score.flagged and not score.expected_ambiguity for score in scores)
    return [
        f"| Product fields correct | {sku_correct}/{field_count} |",
        f"| Quantity fields correct | {quantity_correct}/{field_count} |",
        f"| Ambiguous enquiries flagged | {flagged}/{ambiguous_count} |",
        f"| False ambiguity flags on clear enquiries | {false_flags}/{len(scores) - ambiguous_count} |",
    ]


def evaluate() -> str:
    cases = load_cases()
    scores = [score_case(case, extract_enquiry(case["enquiry"], PACKAGING_CATALOGUE)) for case in cases]

    return "\n".join([
        "# Synthetic enquiry evaluation", "",
        f"The deterministic extractor processed {len(cases)} hand-labelled enquiries. "
        "Field accuracy counts exact matches, including a correct empty field on unresolved lines.",
        "",
        "| Metric | Result |", "| --- | --- |",
        *metric_rows(scores),
        "",
        "| Enquiry | Product fields | Quantity fields | Expected ambiguity | Flagged |",
        "| --- | --- | --- | --- | --- |", *(score.row() for score in scores),
        "",
        "The fixture extractor handles written digits. In the spelled-out quantity case "
        "it asks for the quantity, so that field scores as a miss.", "",
        "Reproduce with `python -m backend.quote_lab.evaluate`.",
    ])


if __name__ == "__main__":
    print(evaluate())
