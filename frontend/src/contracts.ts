export interface Span {
  kind: 'product' | 'quantity' | 'discount';
  start: number;
  end: number;
  text: string;
}

export interface SuggestedLine {
  line_id: number;
  sku: string | null;
  quantity: number | null;
  candidates: { sku: string; name: string }[];
  evidence: Span[];
  questions: {
    code: 'ambiguous_product' | 'unknown_product' | 'missing_quantity';
    question: string;
  }[];
}

export interface QuoteLine {
  sku: string;
  name: string;
  quantity: number;
  unit_price_cents: number;
  subtotal_cents: number;
  discount_cents: number;
  net_cents: number;
}

export interface Quote {
  catalogue_version: string;
  lines: QuoteLine[];
  subtotal_cents: number;
  discount_cents: number;
  net_cents: number;
  tax_cents: number;
  total_cents: number;
  discount_percent: number;
  volume_minimum: number;
  tax_percent: number;
}

export interface Draft {
  id: string;
  enquiry: string;
  extraction: {
    lines: SuggestedLine[];
    discount_mentions: Span[];
    source: 'fixture' | 'ollama';
    model: string | null;
  };
  revision: number;
  catalogue_version: string;
  quote: Quote | null;
}

export interface Approval {
  id: string;
  draft_id: string;
  draft_revision: number;
  approved_at: string;
  quote: Quote;
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    ...(body === undefined ? {} : {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
    cache: 'no-store',
  });
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(typeof payload.detail === 'string' ? payload.detail : 'Check the enquiry and line details.');
  }
  return payload;
}
