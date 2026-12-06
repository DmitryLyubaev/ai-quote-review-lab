import { useEffect, useState } from 'react';
import { api } from './contracts';
import type { Approval, Quote } from './contracts';

const aud = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'AUD' });
const money = (cents: number) => aud.format(cents / 100);

export function QuoteBreakdown({ quote }: { quote: Quote }) {
  return (
    <>
      <div className="table-scroll">
        <table aria-label="Quote line items">
          <thead>
            <tr><th scope="col">Product</th><th scope="col">Qty</th><th scope="col">Unit price</th>
              <th scope="col">Subtotal</th><th scope="col">Discount</th><th scope="col">Net</th></tr>
          </thead>
          <tbody>
            {quote.lines.map((line, index) => (
              <tr key={line.sku + index}>
                <th scope="row">{line.name}<small>{line.sku}</small></th>
                <td>{line.quantity}</td><td>{money(line.unit_price_cents)}</td>
                <td>{money(line.subtotal_cents)}</td>
                <td>{money(line.discount_cents)}</td><td>{money(line.net_cents)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <dl className="totals">
        <div><dt>Subtotal</dt><dd>{money(quote.subtotal_cents)}</dd></div>
        <div><dt>Volume discount ({quote.discount_percent}%)</dt><dd>−{money(quote.discount_cents)}</dd></div>
        <div><dt>Taxable subtotal</dt><dd>{money(quote.net_cents)}</dd></div>
        <div><dt>Tax ({quote.tax_percent}%)</dt><dd>{money(quote.tax_cents)}</dd></div>
        <div className="grand-total"><dt>Total</dt><dd>{money(quote.total_cents)}</dd></div>
      </dl>
    </>
  );
}

export function PrintableQuote({ id }: { id: string }) {
  const [approval, setApproval] = useState<Approval>();
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    api<Approval>('/api/quotes/' + encodeURIComponent(id))
      .then((value) => { if (active) setApproval(value); })
      .catch((problem: unknown) => {
        if (active) setError(problem instanceof Error ? problem.message : 'Could not load the approved quote.');
      });
    return () => { active = false; };
  }, [id]);

  return (
    <main className="print-shell">
      <div className="print-actions">
        <a className="secondary" href="/">New enquiry</a>
        {approval && <button className="primary" onClick={() => window.print()}>Print quote</button>}
      </div>
      <article className="print-sheet">
        {error ? <p role="alert" className="error">{error}</p> : approval ? (
          <>
            <div className="print-heading">
              <span className="status approved-status">Approved</span>
              <h1>Approved quote</h1>
              <p>Packaging supplies</p>
            </div>
            <dl className="quote-meta">
              <div><dt>Quote reference</dt><dd>Q-{approval.id.slice(0, 8).toUpperCase()}</dd></div>
              <div><dt>Catalogue version</dt><dd>{approval.quote.catalogue_version}</dd></div>
              <div><dt>Approved (UTC)</dt><dd>{approval.approved_at.slice(0, 16).replace('T', ' ')}</dd></div>
              <div><dt>Draft revision</dt><dd>{approval.draft_revision}</dd></div>
            </dl>
            <QuoteBreakdown quote={approval.quote} />
            <p className="print-note">Synthetic quote for demonstration.</p>
          </>
        ) : <p role="status">Loading approved quote…</p>}
      </article>
    </main>
  );
}
