import { useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { api } from './contracts';
import type { Approval, Draft, Span, SuggestedLine } from './contracts';
import { QuoteBreakdown } from './quote-view';

const example = 'Please quote 25 standard cartons. Could you apply 20% off?';

type Selection = { line_id: number; sku: string; quantity: string };
type Pending = 'extract' | 'price' | 'approve';

function validQuantity(text: string) {
  return /^[0-9]{1,4}$/.test(text) && Number(text) > 0;
}

function Evidence({ enquiry, spans }: { enquiry: string; spans: Span[] }) {
  const characters = Array.from(enquiry);
  const parts: ReactNode[] = [];
  let cursor = 0;
  for (const span of [...spans].sort((left, right) => left.start - right.start)) {
    if (span.start < cursor) continue;
    parts.push(characters.slice(cursor, span.start).join(''));
    parts.push(
      <mark key={span.kind + span.start} className={'evidence-' + span.kind} title={span.kind}>
        {characters.slice(span.start, span.end).join('')}
      </mark>,
    );
    cursor = span.end;
  }
  parts.push(characters.slice(cursor).join(''));
  return <p className="evidence-text">{parts}</p>;
}

function ReviewLine({ line, selection, disabled, onChange }: {
  line: SuggestedLine;
  selection: Selection;
  disabled: boolean;
  onChange: (selection: Selection) => void;
}) {
  const unresolved = line.questions.filter((question) =>
    question.code === 'missing_quantity' ? !validQuantity(selection.quantity) : !selection.sku);
  return (
    <fieldset className="line-review">
      <legend>Line {line.line_id}</legend>
      <div className="line-fields">
        <label>
          <span>Product</span>
          <select aria-label={'Product for line ' + line.line_id} value={selection.sku} disabled={disabled}
            onChange={(event) => onChange({ ...selection, sku: event.target.value })}>
            <option value="">Choose a product</option>
            {line.candidates.map((candidate) => (
              <option key={candidate.sku} value={candidate.sku}>{candidate.name}</option>
            ))}
          </select>
        </label>
        <label>
          <span>Quantity</span>
          <input aria-label={'Quantity for line ' + line.line_id} type="number" min="1" max="9999"
            placeholder="Enter qty" value={selection.quantity} disabled={disabled}
            onChange={(event) => onChange({ ...selection, quantity: event.target.value })} />
        </label>
      </div>
      {unresolved.length > 0 && (
        <div className="clarification" role="status">
          <strong>Clarification needed</strong>
          <ul>{unresolved.map((question) => <li key={question.code}>{question.question}</li>)}</ul>
        </div>
      )}
    </fieldset>
  );
}

export function ReviewPage() {
  const [enquiry, setEnquiry] = useState('');
  const [draft, setDraft] = useState<Draft>();
  const [selections, setSelections] = useState<Selection[]>([]);
  const [pending, setPending] = useState<Pending>();
  const [error, setError] = useState('');

  const sourceCurrent = draft?.enquiry === enquiry;
  const complete = !!draft && selections.every((line) => line.sku && validQuantity(line.quantity));
  const quoteCurrent = sourceCurrent && !!draft?.quote && selections.every((selection, index) => {
    const priced = draft.quote!.lines[index];
    return priced?.sku === selection.sku && priced.quantity === Number(selection.quantity);
  });

  async function run<T>(kind: Pending, action: () => Promise<T>): Promise<T | undefined> {
    setPending(kind);
    setError('');
    try {
      return await action();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'The request could not be completed.');
      return undefined;
    } finally {
      setPending(undefined);
    }
  }

  async function submitEnquiry(event: FormEvent) {
    event.preventDefault();
    if (pending || !enquiry.trim()) return;
    const next = await run('extract', () => api<Draft>('/api/enquiries', 'POST', { enquiry }));
    if (!next) return;
    setDraft(next);
    setSelections(next.extraction.lines.map((line) => ({
      line_id: line.line_id, sku: line.sku ?? '', quantity: line.quantity?.toString() ?? '',
    })));
  }

  async function confirmDetails(event: FormEvent) {
    event.preventDefault();
    if (!draft || !sourceCurrent || !complete || pending) return;
    const priced = await run('price', () => api<Draft>('/api/drafts/' + draft.id + '/details', 'PUT', {
      revision: draft.revision,
      lines: selections.map((line) => ({ ...line, quantity: Number(line.quantity) })),
    }));
    if (priced) setDraft(priced);
  }

  async function approveQuote() {
    if (!draft || !quoteCurrent || pending) return;
    const approval = await run('approve', () => api<Approval>('/api/drafts/' + draft.id + '/approve', 'POST', {
      revision: draft.revision,
    }));
    if (approval) window.location.assign('/quotes/' + approval.id + '/print');
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div className="wordmark"><span className="brand-icon" aria-hidden="true" />Quote Review Lab</div>
        <span className="mode"><span aria-hidden="true" />Offline demo</span>
      </header>
      <div className="intro">
        <h1>Review a quote</h1>
        <p>Turn a packaging enquiry into an itemised quote you can check and approve.</p>
      </div>
      {error && <p className="error banner" role="alert">{error}</p>}
      <div className="review-grid">
        <section className="panel enquiry-panel" aria-labelledby="enquiry-heading">
          <h2 id="enquiry-heading">Packaging enquiry</h2>
          <form onSubmit={submitEnquiry}>
            <label className="sr-only" htmlFor="enquiry">Packaging enquiry</label>
            <textarea id="enquiry" value={enquiry} onChange={(event) => setEnquiry(event.target.value)}
              maxLength={6000} rows={6} placeholder="Paste the enquiry here…" disabled={!!pending} />
            <div className="actions">
              <button className="primary" disabled={!!pending || !enquiry.trim()} type="submit">
                {pending === 'extract' ? 'Extracting…' : 'Extract details'}
              </button>
              <button className="secondary" type="button" disabled={!!pending} onClick={() => setEnquiry(example)}>
                Use sample enquiry
              </button>
            </div>
          </form>
          {draft && (
            <div className="evidence-panel">
              <div className="section-heading">
                <h3>Source evidence</h3>
                <span className="status">
                  {draft.extraction.source === 'ollama' ? 'Ollama · ' + draft.extraction.model : 'Fixture extractor'}
                </span>
              </div>
              <Evidence enquiry={draft.enquiry} spans={[
                ...draft.extraction.lines.flatMap((line) => line.evidence), ...draft.extraction.discount_mentions,
              ]} />
              <div className="evidence-key" aria-label="Evidence types">
                <span className="evidence-product">Product</span>
                <span className="evidence-quantity">Quantity</span>
                <span className="evidence-discount">Requested discount</span>
              </div>
            </div>
          )}
        </section>
        <div className="quote-column">
          <section className="panel" aria-labelledby="review-heading">
            <div className="section-heading">
              <h2 id="review-heading">Review details</h2>
              {draft && <span className="status">{complete ? 'Details ready' : 'Needs clarification'}</span>}
            </div>
            {draft ? (
              <form onSubmit={confirmDetails}>
                {draft.extraction.lines.map((line, index) => (
                  <ReviewLine key={line.line_id} line={line} selection={selections[index]} disabled={!!pending}
                    onChange={(updated) => setSelections((current) =>
                      current.map((selection) => selection.line_id === updated.line_id ? updated : selection))} />
                ))}
                {draft.extraction.discount_mentions.length > 0 && (
                  <div className="discount-note">
                    <span>Requested discount</span>
                    {draft.extraction.discount_mentions.map((span) => <strong key={span.start}>{span.text}</strong>)}
                    <small>Pricing uses the catalogue rules.</small>
                  </div>
                )}
                {!sourceCurrent && <p className="muted">Extract details to review the changed enquiry.</p>}
                <button className="primary" type="submit" disabled={
                  !sourceCurrent || !complete || !!pending || quoteCurrent
                }>
                  {pending === 'price' ? 'Calculating…' : draft.quote ? 'Recalculate draft' : 'Confirm details'}
                </button>
              </form>
            ) : <p className="empty">Extract an enquiry to review the suggested products and quantities.</p>}
          </section>
          <section className="panel" aria-labelledby="pricing-heading">
            <div className="section-heading">
              <h2 id="pricing-heading">Draft pricing</h2>
              {draft?.quote && <span className="status">{draft.quote.catalogue_version}</span>}
            </div>
            {draft?.quote ? (
              <>
                {!quoteCurrent && <p className="clarification" role="status">Recalculate the draft before approving.</p>}
                <QuoteBreakdown quote={draft.quote} />
              </>
            ) : <p className="empty">Confirm the details to calculate an itemised quote.</p>}
            <div className="pricing-action">
              <button className="primary" type="button" disabled={!quoteCurrent || !!pending}
                onClick={() => void approveQuote()}>
                {pending === 'approve' ? 'Approving…' : 'Approve quote'}
              </button>
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}
