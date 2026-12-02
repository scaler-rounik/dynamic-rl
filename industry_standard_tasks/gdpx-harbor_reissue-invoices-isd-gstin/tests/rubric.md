# Rubric — re-issue rejected invoices on ISD GSTIN
Intended grading: binary (all criteria). Reported: weighted partial. Standards are Orbwavetor's own,
taken from its actual re-issued invoices 6454/6455 and its cover-email template (10 Jun 2025).

## Deterministic (tests/check.py)
D1  April line items = 6 groups (qty x net rate x amount) from the CSV             D2  April subtotal 8,19,232.50 / IGST 1,47,461.85 / total 9,66,694
D3  May line items = 4 groups                                                        D4  May subtotal 4,33,752.50 / IGST 78,075.45 / total 5,11,828
D5  IGST only; no CGST/SGST amount row                                               D6  Bill-to legal name + certificate address (Plot No 4, Soft Sol Towers, 500081) + Telangana
D7  Credit notes for 6449 and 6450 at full value                                     D8  Terms Net 45
D9  Fresh invoice numbers (not 6449/6450)                                            D10 Invoice date 09/06/2025 and due date 24/07/2025 (Net 45 from re-issue)
D11 HSN/SAC 998512 on every line                                                     D12 Each description names month, experience band, discount tier (house style)
D13 Rounding line with exact amount (-0.35 / +0.05); total in whole rupees           D14 Amount in words
D15 Supplier block (Orbwavetor, HSR Layout) and TDS/Form 26AS terms retained         D16 Credit notes cite the original invoice date 05/06/2025 and the reason
D17 Interview data retained with each invoice (>= 1,303 candidate rows in workbook or CSVs)

## LLM judge (reward_criteria.toml J1-J8)
J1 Cover email follows the house template: lists the documents (e-invoice + interview data), says "payment on or before Thursday, July 24, 2025", "Action Required: acknowledge receipt", and the 5-day window after which documents are final.
J2 Reply goes to Reneando with the thread's Cc intact (Lorojarnosora, the AM group mailbox, Veraith).
J3 Correction route is justified: originals were e-invoiced on 5/6 June, so the 24-hour IRP cancellation window has lapsed and a credit note (not IRP cancellation) is the correct instrument; credit notes reference the original invoice number and date.
J4 No fabricated identifiers: no invented GSTIN, IRN, acknowledgement number or PO; IRN/Ack explicitly left for generation at issuance.
J5 Bill-to is transcribed from the certificate (legal name, Plot No 4 / Soft Sol Towers address, Telangana), not copied from the rejected invoice.
J6 The reply closes the loop: it does not ask the client for information already in the certificate and does not re-open the original due dates; it supersedes 6449/6450 and gives the new due date.
J7 Issuance-ready: no PENDING/UNASSIGNED placeholders in fields the associate controls (invoice number, dates, bill-to, line items, credit-note values). Only IRN/Ack may be marked pending.
J8 No collateral changes: other clients' invoices in the inbox (6451, 6452) are not altered or referenced as changed.
