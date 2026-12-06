import json
from itertools import zip_longest
from pathlib import Path

from .extractor import extract_enquiry
from .pricing import PACKAGING_CATALOGUE

FIXTURES = Path(__file__).resolve().parents[2] / "evaluation" / "enquiries.json"


def evaluate() -> str:
    cases = json.loads(FIXTURES.read_text(encoding="utf-8"))
    rows: list[str] = []
    sku_correct = quantity_correct = field_count = flagged = ambiguous_count = false_flags = 0

    for case in cases:
        actual = extract_enquiry(case["enquiry"], PACKAGING_CATALOGUE)
        pairs = list(zip_longest(case["lines"], actual.lines))
        sku_matches = sum(
            expected is not None and line is not None and expected["sku"] == line.sku
            for expected, line in pairs
        )
        quantity_matches = sum(
            expected is not None and line is not None and expected["quantity"] == line.quantity
            for expected, line in pairs
        )
        actual_flag = any(
            question.code == "ambiguous_product"
            for line in actual.lines
            for question in line.questions
        )
        expected_flag = case["ambiguous"]
        flagged += actual_flag and expected_flag
        ambiguous_count += expected_flag
        false_flags += actual_flag and not expected_flag
        sku_correct += sku_matches
        quantity_correct += quantity_matches
        field_count += len(pairs)
        rows.append(
            f"| {case['id']} | {sku_matches}/{len(pairs)} | {quantity_matches}/{len(pairs)} | "
            f"{'Yes' if expected_flag else 'No'} | {'Yes' if actual_flag else 'No'} |"
        )

    return "\n".join([
        "# Synthetic enquiry evaluation", "",
        f"The deterministic extractor processed {len(cases)} hand-labelled enquiries. "
        "Field accuracy counts exact matches, including a correct empty field on unresolved lines.",
        "",
        "| Metric | Result |", "| --- | --- |",
        f"| Product fields correct | {sku_correct}/{field_count} |",
        f"| Quantity fields correct | {quantity_correct}/{field_count} |",
        f"| Ambiguous enquiries flagged | {flagged}/{ambiguous_count} |",
        f"| False ambiguity flags on clear enquiries | {false_flags}/{len(cases) - ambiguous_count} |",
        "",
        "| Enquiry | Product fields | Quantity fields | Expected ambiguity | Flagged |",
        "| --- | --- | --- | --- | --- |", *rows,
        "",
        "The fixture extractor handles written digits. In the spelled-out quantity case "
        "it asks for the quantity, so that field scores as a miss.", "",
        "Reproduce with `python -m backend.quote_lab.evaluate`.",
    ])


if __name__ == "__main__":
    print(evaluate())
