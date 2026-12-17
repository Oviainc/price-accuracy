# Price Accuracy: Prix en Rayon Prouvé

![Price Accuracy](docs/banner.svg)

A shelf-tag, flyer and till price-accuracy sentinel for
grocery, pharmacy and hardware chains. Three prices describe
the same item, the price in the flyer, the price on the
shelf-edge tag and the price the till charges, and they drift
apart quietly: a tag never changed when the flyer turned, a
tag changed to the wrong figure, a till file that kept the
old price for a whole flyer week. The shopper finds the
difference first, and under a scanning code the store pays
for it. Price Accuracy reads the chain's own flyer, shelf
captures, till records and claim records, and holds every
price against the flyer price in force at that store on that
date. It produces a **dated register** (Markdown and JSON)
and a **store chase list** for the corrections still open.

Pure Python standard library. Local only: files in, files
out, nothing is sent anywhere, no point-of-sale system is
called, and no photograph is read.

## What it checks

| Check | Rule |
|---|---|
| Shelf tag mismatch | A shelf capture whose tag price differs from the flyer price in force at that store on the capture date is flagged at the difference, with the direction stated |
| Till overcharge | A till record charged above the flyer price in force that day is flagged at the difference: dollars proven overcharged |
| Till undercharge | A till record charged below the flyer price in force is flagged at the difference as margin leaking, totalled on its own line and never mixed into the overcharge or claim dollars |
| Claim without a proven cause | A claim recorded as paid, on a store and sku whose records for the claim date show captures or till records and no mismatch in any of them, is flagged for human review at the amount paid out, never accused |
| Open exposure | A proven till overcharge that no claim recorded for the same store and sku answers inside the 30-day claim window is flagged as exposure still open, at the overcharge's own dollars, never added to the overcharge total a second time |

The flyer price in force is the price of the flyer row whose
window covers the date, both boundary days included, and
whose store scope covers the store. The regular price is
recorded for context and is never used as the price in
force.

No-invention rule: a record the flyer cannot price is
reported as **not checked**, never flagged. A capture or
till record outside every flyer window for its sku, a
capture at a store the flyer scope excludes, a record with
no price or no date: each lands in the not-checked list with
its reason, and a human reviews that list before any
correction or claim response is approved.

## Cures, claims and chases

A correction counts only when a later record proves it. A
tag flag is **cured** when a later capture at the same store,
for the same sku, shows the tag at the flyer price in force
on that later date; a later capture still showing a wrong
tag cures nothing, and neither does a capture outside every
flyer window. A till flag is cured the same way, on a later
till record at the correct price.

The claim log matches each claim to its proven mismatch: a
till overcharge for the same store and sku inside the
30-day claim window ending on the claim date, or a tag
mismatch at the same store and sku on the claim date itself.
A paid claim whose date the records do not cover at all is
not checked. A paid claim with records that day and no
mismatch in any of them is flagged for review under check 4.

Chase staging counts from the date an item opened: under 5
days the item sits inside the correction window and is not
chased; 5 to 9 days is stage 1, **reminder**; 10 days and
over is stage 2, **escalation**. The chase list carries the
uncured tag mismatches and the open exposures, grouped per
store, with a draft line per item in English, French and
Spanish. Undercharges are not chased: the margin line
belongs to head office. Nothing is sent: the list is a draft
for one human approval.

## Input formats

Four files, all formats documented field by field in
`price_accuracy/model.py`.

**Flyer CSV** (header row required):

```
chain, sku, description, flyer_price, regular_price,
flyer_start, flyer_end, store_scope
```

- `store_scope`: `all` or blank covers every store in the
  chain; otherwise store names separated by `;`, for example
  `Laval; Longueuil`. A record at a store outside the scope
  has no flyer price in force and is not checked.
- When two rows for the same sku cover the same date and
  store, the row with the later `flyer_start` governs.

**Shelf captures CSV**:

```
chain, capture_id, store, sku, shelf_price, capture_date,
photo_ref
```

- `photo_ref` is the reference of the photograph the capture
  came from. V1 reads the row, never the photo.

**Till records CSV**:

```
chain, store, sku, till_date, till_price
```

**Claims CSV** (optional):

```
chain, claim_id, store, sku, claim_date, amount, status
```

- `status` is kept as recorded. Only a claim whose status
  reads `paid` can be flagged as paid without a proven cause.

## Run

```
python -m price_accuracy flyer.csv captures.csv till.csv \
    --claims claims.csv --out ./out --today 2027-01-21
```

`--claims` is optional; without it every proven overcharge
stands as open exposure. `--today` fixes the register date
and the chase staging (default: the real current date). Rows
are grouped by `chain`, and three outputs are written per
chain: the register (`.md` and `.json`) and the chase list
(`.md`).

Demo, on the fictional sample book in `samples/` (chain
"Marché Verger", three stores, one flyer week of
2027-01-07 to 2027-01-13 plus the following week of till
records, register date 2027-01-21):

```
python -m price_accuracy samples/flyer-sample.csv \
    samples/captures-sample.csv samples/till-sample.csv \
    --claims samples/claims-sample.csv \
    --out out --today 2027-01-21
```

Result: 12 flyer rows, 12 captures and 14 till records read
across 3 stores and 12 SKUs, with **8 flags**: three shelf
tag mismatches ($1.70 of price divergence: one tag never
changed off the old regular price, one tag changed to the
wrong figure, one tag wrong on the flyer's last day), two
till overcharges totalling **$1.60 proven**, one till
undercharge leaking **$0.30** of margin (noted apart, never
claim dollars), one claim paid with no proven cause
(**$5.99**, flagged for review) and one open exposure of
**$1.00**. Of the 3 claims on record ($15.57 paid out), 1 is
matched to its proven overcharge and 1 stands not checked
because the records hold nothing for its store, sku and day.
Two corrections are proven cured, one tag and one till, each
by a later record at the correct price. Four records stand
not checked: a capture at a store the flyer scope excludes,
a capture after the flyer window closed, a till record after
the window closed, and the uncovered claim. Three chases are
due: two escalations and one reminder.

Tests: `python -m unittest discover -s tests` from this
directory. 51 tests cover flyer window boundary days and
store scope, every check firing, staying silent and landing
in not checked, the undercharge separation, cure proof
including the still-wrong and outside-window cases, claim
matching inside and outside the claim window, chase staging
at its day boundaries, loader validation, a clean book
producing zero findings, and the demo figures above, so the
README and the register can never drift apart.

## Honest limits

- **CSV captures only, no photo reading in v1.** Captures
  arrive as rows carrying a photo reference; the batch photo
  reading of shelf-edge tags is a later layer, and nothing
  in this build fakes it.
- **No live point-of-sale or planogram feed.** Till records
  arrive as a CSV export; nothing connects to a till, a
  planogram system or a flyer production system.
- **One chain and one flyer cycle shape in v1.** The window
  and scope rules are one chain's flyer shape per run; a
  banner running several flyer calendars runs the tool once
  per calendar until multi-calendar packs land.
- **No legal opinion on scanning-code obligations.** The
  tool reports mismatches against the flyer's own prices and
  logs the claims the chain recorded; what a scanning code
  obliges the chain to pay, and to whom, is a question for
  the chain and its advisers, never for the register.
- **A human approves every correction and every claim
  response.** The chase list and the claim log are drafts
  and evidence. Store staff make the corrections, and a
  human answers every claim.
- **Accuracy is only as good as the records.** A capture
  taken at the wrong shelf, or a till export that drops a
  store, reconciles wrong; the register shows its evidence
  per flag so a human can see exactly what each flag rests
  on.
- Pricing, promotion and assortment decisions stay with the
  retailer, never with the machine.
