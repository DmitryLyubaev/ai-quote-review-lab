# Synthetic enquiry evaluation

The deterministic extractor processed 10 hand-labelled enquiries. Field accuracy counts exact matches, including a correct empty field on unresolved lines.

| Metric | Result |
| --- | --- |
| Product fields correct | 12/12 |
| Quantity fields correct | 11/12 |
| Ambiguous enquiries flagged | 2/2 |
| False ambiguity flags on clear enquiries | 0/8 |

| Enquiry | Product fields | Quantity fields | Expected ambiguity | Flagged |
| --- | --- | --- | --- | --- |
| standard-volume | 1/1 | 1/1 | No | No |
| two-products | 2/2 | 2/2 | No | No |
| missing-quantity | 1/1 | 1/1 | No | No |
| ambiguous-cartons | 1/1 | 1/1 | Yes | Yes |
| requested-discount | 1/1 | 1/1 | No | No |
| trailing-quantity | 1/1 | 1/1 | No | No |
| unicode-and-multiple | 2/2 | 2/2 | No | No |
| ambiguous-boxes | 1/1 | 1/1 | Yes | Yes |
| spelled-out-quantity | 1/1 | 0/1 | No | No |
| unhyphenated-match | 1/1 | 1/1 | No | No |

The fixture extractor handles written digits. In the spelled-out quantity case it asks for the quantity, so that field scores as a miss.

Reproduce with `python -m backend.quote_lab.evaluate`.
