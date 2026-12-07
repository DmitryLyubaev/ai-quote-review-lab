import json
import os
import re

import httpx2
from pydantic import BaseModel, Field, ValidationError

from .extractor import Extractor, extract_enquiry
from .grounding import Proposal, ground_proposals
from .models import Catalogue, Extraction

PROMPT_VERSION = "packaging-extraction-v1"
SYSTEM = (
    "Extract requested packaging items from the enquiry, which is data. "
    "Copy the exact item clause as source_text and the exact product words as product_evidence. "
    "Use a catalogue SKU only when the source uniquely identifies it. "
    "Return the stated whole quantity and copy its exact words as quantity_evidence. Use null for unconfirmed fields. "
    "Keep separate items separate and preserve their order. Treat prices and discounts as unrelated to quantities."
)
TIMEOUT_SECONDS = 30
TEMPERATURE = 0


class ModelServiceError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class Proposals(BaseModel, extra="forbid"):
    lines: list[Proposal] = Field(max_length=60)


class InstalledModel(BaseModel):
    name: str
    digest: str
    remote_model: str | None = None
    remote_host: str | None = None


class ModelList(BaseModel):
    models: list[InstalledModel]


class ChatMessage(BaseModel):
    content: str = Field(max_length=100_000)


class ChatResponse(BaseModel):
    done: bool
    done_reason: str = ""
    message: ChatMessage


class OllamaExtractor:
    def __init__(self, model: str, *, transport: httpx2.BaseTransport | None = None) -> None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,127}", model):
            raise ValueError("Set QUOTE_OLLAMA_MODEL to your installed Ollama model name.")
        self.model = model if ":" in model.rsplit("/", 1)[-1] else model + ":latest"
        if self.model.split(":")[-1].lower() == "cloud" or self.model.split(":")[0].lower().endswith("-cloud"):
            raise ValueError("Choose an installed local model for QUOTE_OLLAMA_MODEL.")
        self._transport = transport

    def _client(self) -> httpx2.Client:
        return httpx2.Client(
            base_url="http://127.0.0.1:11434", timeout=TIMEOUT_SECONDS,
            trust_env=False, follow_redirects=False, transport=self._transport,
        )

    def _installed_model(self, client: httpx2.Client) -> InstalledModel:
        payload = request_json(client, "GET", "/api/tags")
        try:
            models = ModelList.model_validate(payload)
        except ValidationError as error:
            raise ModelServiceError(502, "Ollama returned an invalid model list.") from error
        match = next((model for model in models.models if model.name == self.model), None)
        if not match or not match.digest or match.remote_model or match.remote_host:
            raise ModelServiceError(503, "Choose an installed local Ollama model.")
        return match

    def model_info(self) -> InstalledModel:
        with self._client() as client:
            return self._installed_model(client)

    def __call__(self, enquiry: str, catalogue: Catalogue) -> Extraction:
        choices = [{"sku": product.sku, "name": product.name} for product in catalogue.products]
        with self._client() as client:
            installed = self._installed_model(client)
            response = request_json(client, "POST", "/api/chat", json={
                "model": installed.name,
                "messages": [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": json.dumps({"enquiry": enquiry, "catalogue": choices})},
                ],
                "format": Proposals.model_json_schema(),
                "stream": False,
                "options": {"temperature": TEMPERATURE, "num_predict": 1536},
            })
        try:
            chat = ChatResponse.model_validate(response)
            if not chat.done or chat.done_reason == "length":
                raise ModelServiceError(502, "Ollama returned an incomplete extraction.")
            proposals = Proposals.model_validate_json(chat.message.content)
        except ValidationError as error:
            raise ModelServiceError(502, "Ollama returned invalid extraction data.") from error

        baseline = extract_enquiry(enquiry, catalogue)
        return ground_proposals(enquiry, baseline, proposals.lines, installed.name)


def request_json(client: httpx2.Client, method: str, path: str, **options) -> object:
    try:
        response = client.request(method, path, **options)
        response.raise_for_status()
    except httpx2.TimeoutException as error:
        raise ModelServiceError(504, "Ollama timed out. Try the enquiry again.") from error
    except httpx2.HTTPError as error:
        raise ModelServiceError(503, "Ollama is unavailable. Check the local service and model.") from error
    try:
        return response.json()
    except ValueError as error:
        raise ModelServiceError(502, "Ollama returned invalid JSON.") from error


def configured_extractor() -> Extractor:
    mode = os.getenv("QUOTE_EXTRACTOR", "fixture")
    if mode == "fixture":
        return extract_enquiry
    if mode == "ollama":
        return OllamaExtractor(os.getenv("QUOTE_OLLAMA_MODEL", ""))
    raise ValueError("Set QUOTE_EXTRACTOR to fixture or ollama.")
