# hospital-bill-check

**Before you pay a hospital bill, check it line by line — and see how much
insurance is likely to cut.**

At discharge, a family gets a long itemised bill and very little time.
Overbilling hides in volume: a test billed twice, medicines above the
printed MRP, 40 pairs of gloves in one day, housekeeping billed separately.
Then insurance cuts the claim again — room above your policy limit,
consumables not covered, co-pay — and the family cannot tell which cuts
are fair and which to challenge.

This is a free, offline tool. You type (or copy) the bill lines into a
simple file on your own computer. Nothing is uploaded anywhere. It gives
you a numbered list of questions to take to the billing desk, and — if you
give it your policy numbers — an estimate of what the insurer may pay and
what you may pay.

## Quick start

You need Python 3.10 or newer. No installs, no account, no internet.

```bash
python -m hospital_bill_check template > my-bill.csv   # sample file to edit
python -m hospital_bill_check check my-bill.csv
```

Add your policy numbers to also estimate the insurance cut:

```bash
python -m hospital_bill_check check my-bill.csv \
  --room-limit 5000 --room-actual 8000 --copay 10
```

## Example

The sample bill (`examples/sample-bill.csv`) is a 4-day stay: room
Rs 8,000/day, nursing, doctor visits, one medicine above MRP, a blood
test, and 40 pairs of gloves. The policy allows Rs 5,000/day room rent
with 10% co-pay. Real output:

```
Hospital bill check
===================

Lines checked : 6
Lines add to  : Rs 47,630.00

Where the money went:
  consumables    Rs 1,000.00
  diagnostics    Rs 450.00
  doctor         Rs 8,000.00
  nursing        Rs 6,000.00
  pharmacy       Rs 180.00
  room           Rs 32,000.00

Questions to ask the billing desk (numbered — take this list):
1. [QUESTION] Above printed MRP: Tab. Paracetamol 650  [amount in question: Rs 36.00]
   Row 5: charged Rs 15/unit, printed MRP Rs 12. Medicines cannot be sold above MRP.
2. [CHECK] Usually included, billed separately: Gloves (pair)  [amount in question: Rs 1,000.00]
   Row 7: Rs 1,000.00. Items like this are commonly treated as non-payable/subsumed in room or procedure charges — ask why it is billed separately, and expect insurance to cut it even if the hospital keeps it.
3. [CHECK] Very high quantity: gloves on 2026-12-14
   40 gloves charged in one day. Ask for the consumables sheet showing where they were used.
4. [CHECK] Heads that should NOT get the proportionate cut
   Pharmacy, diagnostics, implants, ICU and consumables here total Rs 1,630.00. Many policy wordings bar cutting these for a room upgrade — if the settlement letter cuts them, ask for the clause.

Total amount covered by the flags above: Rs 1,036.00 (flags can overlap, so this is not a promised refund).

Insurance estimate (from the policy numbers you gave):
  - Rs 17,250.00  Proportionate cut: room Rs 8,000/day vs eligible Rs 5,000/day, applied only to room/nursing/doctor/OT (Rs 46,000.00)
  - Rs 3,038.00  Co-pay 10% of the remaining eligible amount
  Insurer may pay : Rs 27,342.00
  You may pay     : Rs 20,288.00
  This is an estimate from your inputs, not the insurer's decision. Your policy wording decides.
```

Notice the proportionate cut: because the room cost more than the policy
allows, room/nursing/doctor charges are cut in the same ratio
(5,000/8,000). Medicines, tests, implants, ICU and consumables are **not**
cut this way in many Indian policy wordings — the tool flags them so you
can challenge a settlement letter that cuts them.

## What it checks

- **Maths** — quantity x rate does not equal the line amount; lines do
  not add up to the printed bill total (`--bill-total`).
- **Duplicates** — same date, same item, same amount billed again.
- **Above MRP** — a medicine charged above its printed MRP (add the `mrp`
  column from the strip/pack).
- **Usually-included items billed separately** — gloves, gauze, admission
  kit, housekeeping and similar items insurers commonly treat as
  non-payable or already included in room/procedure charges.
- **Impossible quantities** — e.g. more than 20 pairs of gloves in a day.
- **Estimate overrun** — final bill vs the written admission estimate
  (`--estimate`).
- **Insurance estimate** — non-payables out, consumables out (if your
  policy does not cover them, `--consumables-covered no`), proportionate
  room-rent cut on room-linked heads only, disease sub-limit
  (`--sublimit`), deductible (`--deductible`), then co-pay (`--copay`).
  Every cut is shown as its own line so you can match it against the
  insurer's settlement letter.

## Your bill file

CSV (comma, semicolon or tab) or JSON. Only `item` and `amount` are
required; `date`, `category`, `qty`, `rate` and `mrp` make the checks
stronger. Dates can be `12/12/2026` or `2026-12-12`; amounts can be
`Rs 1,10,000`. If you leave `category` blank, the tool guesses it from
the item name (room, nursing, doctor, ot, icu, pharmacy, diagnostics,
implant, consumables, nonpayable) and tells you which lines it could not
classify. Output formats: `--format text|md|json`, plus `--out FILE` to
save the report. Exit code 0 = no flags, 1 = flags found, 2 = file error.

## Honest limitations

- A flag means **"question this line"**, never "this is fraud". A duplicate
  may be a medicine genuinely given twice — ask for the record.
- The insurance estimate uses only the numbers you give it and the
  deduction order documented in `hospital_bill_check/audit.py`. Waiting
  periods, exclusions, package rates, TPA discounts and your exact policy
  wording can all change the real settlement. This is not insurance,
  medical or legal advice.
- It cannot tell whether a treatment or test was needed. Only your
  discharge summary and treating doctor can.
- You still have to type the bill lines in. There is no photo/OCR reading,
  by design: your bill never leaves your computer.

## Why this exists

Guides tell families to check the itemised bill line by line, and some
services will audit it if you send the bill to them. This tool does the
arithmetic part yourself, offline, in plain language — including the
proportionate-deduction rule that generic calculators often apply to the
whole bill, even to medicines and implants that many policy wordings
protect.

## Tests

```bash
python -m unittest discover -s tests
```

## Licence

MIT — see `LICENSE`.
