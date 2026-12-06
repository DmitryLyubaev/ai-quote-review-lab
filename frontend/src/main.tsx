import { createRoot } from 'react-dom/client';
import { ReviewPage } from './review';
import { PrintableQuote } from './quote-view';
import './style.css';

const printMatch = /^\/quotes\/([^/]+)\/print\/?$/.exec(window.location.pathname);
createRoot(document.getElementById('root')!).render(
  printMatch ? <PrintableQuote id={printMatch[1]} /> : <ReviewPage />,
);
