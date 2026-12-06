# AI Quote Review Lab

A local portfolio demo for reviewing synthetic packaging enquiries. The deterministic extractor highlights the source words for each suggestion. The salesperson confirms product and quantity, reviews the itemised draft, and approves it for printing.

[Watch the successful quote and ambiguous enquiry](docs/quote-review-demo.webm)

## Setup

Use Python 3.14 and Node.js 24. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn backend.quote_lab.main:app --host 127.0.0.1 --port 8000
```

On macOS or Linux, activate with `source .venv/bin/activate`. Open [the local review screen](http://127.0.0.1:8000). The server creates the local SQLite file under `.data/`.

## Try the demo

1. Paste `Please quote 25 standard cartons. Could you apply 20% off?` and select **Extract details**.
2. Review the highlighted product, quantity and requested discount. Select **Confirm details**. The draft shows A$300.00 subtotal, A$30.00 volume discount, A$270.00 taxable subtotal, and A$27.00 tax. The total is **A$297.00**.
3. Edit the quantity and select **Recalculate draft** to save the revised price. **Approve quote** opens the stored quote. Use **Print quote** to print it or save it as PDF from the browser.
4. Start a new enquiry with `Could you quote 25 cartons?` to see the product clarification and the disabled approval action.

Catalogue `packaging-v1` gives a 10% discount on carton lines of at least 25 units. The pricing service applies 10% tax to the discounted subtotal and rounds half up to a cent. The approval stores the draft revision, catalogue version, itemised amounts and total. A repeated approval for the same revision returns the same snapshot.

## Evaluation and tests

| Offline fixture metric | Result |
| --- | --- |
| Product fields correct | 12/12 |
| Quantity fields correct | 11/12 |
| Ambiguous enquiries flagged | 2/2 |
| False ambiguity flags on clear enquiries | 0/8 |

The [evaluation report](docs/evaluation.md) lists all 10 hand-labelled synthetic cases and the spelled-out quantity miss. The application and checks use the deterministic fixture extractor.

```sh
python -m pytest -q
python -m backend.quote_lab.evaluate
npm --prefix frontend run build
npm --prefix frontend exec -- playwright install chromium
npm --prefix frontend run test:e2e
```

GitHub Actions runs these checks on Ubuntu and verifies the generated evaluation table. Playwright serves the built app through a local FastAPI process and uses a fresh SQLite file. Set `QUOTE_PYTHON` when Playwright needs a specific Python executable.
