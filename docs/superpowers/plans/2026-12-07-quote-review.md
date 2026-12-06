# Quote Review Implementation Plan

**Goal** Deliver an offline enquiry-to-print flow and record the evidence for the fixture extractor's accuracy.

**Architecture** FastAPI serves a compiled React review screen and quote APIs. SQLite stores a versioned catalogue, current draft revisions and immutable approvals.

**Tech stack** Python, FastAPI, Pydantic, SQLite, pytest, React, TypeScript and Playwright.

- [x] Write failing API tests for extraction evidence and clarification, configured prices, revisions and approval persistence.
- [x] Implement the extraction, pricing and approval services behind those tests.
- [x] Run one Playwright flow from enquiry through approval and print, then wire the same checks to GitHub Actions.
- [x] Generate the evaluation table and record the two synthetic demo flows.
