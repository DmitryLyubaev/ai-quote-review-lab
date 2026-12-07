# Local Model Adapter Implementation Plan

**Goal** Add an optional loopback Ollama extractor and compare it independently with the existing fixture baseline.

- [x] Add API tests with scripted Ollama responses for grounding, ambiguity, pricing, timeout handling and the default mode.
- [x] Pass an explicit extractor into the quote store. Validate model suggestions and keep review and pricing on the existing server path.
- [x] Label the extractor in the review screen and add a separate evaluation command using the same labelled enquiries.
- [x] Document the local runtime prerequisites and the separate benchmark command.
