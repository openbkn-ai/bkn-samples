# Supply Chain sample 0.1.27

- Import inventory keys and purchase order, purchase request, and work order line identifiers as strings, preserving leading zeros. Use matching key types for the purchase-order-to-purchase-request relation.
- Use the calendar delivery date for in-transit supplies in material coverage and scheduling, including the requested deadline. Purchase lines without a valid delivery date are excluded from overdue follow-up.
- This candidate supports OpenBKN 0.2.2 through 0.3.0, inclusive.
- Import source document, customer and BOM substitution group identifiers as strings. Store inventory purchase quantities as fixed-point decimals and preserve missing values.
