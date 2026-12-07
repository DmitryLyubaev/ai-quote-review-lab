import argparse
import os
from pathlib import Path
from statistics import median
from time import perf_counter

from .evaluate import CaseScore, load_cases, metric_rows, score_case
from .ollama import PROMPT_VERSION, TEMPERATURE, TIMEOUT_SECONDS, ModelServiceError, OllamaExtractor
from .pricing import PACKAGING_CATALOGUE


def evaluate_ollama(extractor: OllamaExtractor) -> str:
    model = extractor.model_info()
    scores: list[CaseScore] = []
    rows: list[str] = []
    completed_times: list[float] = []
    failures = 0
    for case in load_cases():
        start = perf_counter()
        try:
            actual = extractor(case["enquiry"], PACKAGING_CATALOGUE)
            status = "Completed"
        except ModelServiceError as error:
            actual = None
            failures += 1
            status = f"Failed ({error.status})"
        elapsed_ms = (perf_counter() - start) * 1000
        if actual is not None:
            completed_times.append(elapsed_ms)
        score = score_case(case, actual)
        scores.append(score)
        rows.append(f"{score.row()} {status} | {elapsed_ms:.0f} ms |")

    try:
        final_model = extractor.model_info()
    except ModelServiceError:
        identity = "The model digest could not be rechecked after the run."
    else:
        if final_model.digest != model.digest:
            raise ModelServiceError(409, "The Ollama model changed during evaluation. Run the benchmark again.")
        identity = "The model digest was identical at the start and end of the run."
    median_latency = f"{median(completed_times):.0f} ms" if completed_times else "n/a"
    return "\n".join([
        "# Ollama model evaluation", "",
        f"- Model `{model.name}`",
        f"- Model digest `{model.digest}`",
        f"- Prompt `{PROMPT_VERSION}`",
        f"- Temperature {TEMPERATURE}, request timeout {TIMEOUT_SECONDS} seconds",
        "", identity, "",
        f"The Ollama adapter and its evidence checks processed {len(scores)} hand-labelled "
        "synthetic enquiries. Failed calls count as misses for all expected fields.",
        "Ambiguity scores measure the adapter with the fixture matcher's clarification rules.",
        "", "| Metric | Result |", "| --- | --- |",
        *metric_rows(scores),
        f"| Failed enquiries | {failures}/{len(scores)} |",
        f"| Median completed enquiry latency | {median_latency} |",
        "", "| Enquiry | Product fields | Quantity fields | Expected ambiguity | Flagged | Status | Latency |",
        "| --- | --- | --- | --- | --- | --- | --- |", *rows,
    ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate an installed local Ollama model.")
    parser.add_argument("--model", default=os.getenv("QUOTE_OLLAMA_MODEL"))
    parser.add_argument("--output", type=Path, help="Write a Markdown report to this path.")
    args = parser.parse_args()
    if not args.model:
        parser.error("provide --model or set QUOTE_OLLAMA_MODEL")
    try:
        report = evaluate_ollama(OllamaExtractor(args.model))
    except (ModelServiceError, ValueError) as error:
        raise SystemExit(str(error)) from error
    if args.output:
        args.output.write_text(report + "\n", encoding="utf-8", newline="\n")
    else:
        print(report)


if __name__ == "__main__":
    main()
