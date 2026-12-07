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

The [fixture evaluation report](docs/evaluation.md) lists all 10 hand-labelled synthetic cases and the spelled-out quantity miss. The application uses the deterministic fixture extractor by default. CI uses the fixture for the browser flow and scripted HTTP responses for the Ollama tests.

```sh
python -m pytest -q
python -m backend.quote_lab.evaluate
npm --prefix frontend run build
npm --prefix frontend exec -- playwright install chromium
npm --prefix frontend run test:e2e
```

GitHub Actions runs these checks on Ubuntu and verifies the generated evaluation table. Playwright serves the built app through a local FastAPI process and uses a fresh SQLite file. Set `QUOTE_PYTHON` when Playwright needs a specific Python executable.

## Optional local Ollama extractor

Once Ollama and a local model are available, start Ollama on `127.0.0.1:11434` with its cloud features disabled. In the shell running the quote lab, choose that installed model tag and start the app.

```powershell
$env:QUOTE_EXTRACTOR = 'ollama'
$env:QUOTE_OLLAMA_MODEL = '<installed-model-tag>'
python -m uvicorn backend.quote_lab.main:app --host 127.0.0.1 --port 8000
```

The review screen identifies the extractor. Ollama receives the enquiry and catalogue SKU names. The app validates its JSON and confirms evidence against the original text and the fixture matcher's item locations. Unverified fields require clarification. The pricing service still calculates the quote from the versioned catalogue.

Set `QUOTE_EXTRACTOR` to `fixture` and restart the app to return to the default.

For a real benchmark, run the same labelled enquiries locally and save a separate report.

```powershell
python -m backend.quote_lab.evaluate_ollama --model '<installed-model-tag>' --output ollama-evaluation.md
```

The report records the model tag and digest, prompt version, accuracy, failed enquiries, and latency. Real-model results are pending a local runtime and model. See the [Ollama local configuration guide](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features).
