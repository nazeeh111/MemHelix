# Chronological follow-up on returning accounts

This is an external-validity follow-up after scoring the four [primary tasks](study.md). It tests the unchanged retrieval manager on real repeated account IDs and recorded dates. The primary claims, scores and policies stay fixed. We design the adapter from published metadata, the workbook layout and generated fixtures. Register the adapter, analysis, evaluation code and book checksum before fitting any customer. Publish the digest of every fitted controller before reading later orders. No decision to include a history in adaptation depends on a later purchase.

## Question and observation model

Suppose a returning customer selects an item for an order. Can the service suggest the day's eventual order quantity from that account's old baskets? A request supplies only a stock code and its catalogue description. The target is the positive number of units ordered for that item on the day, treated as a categorical exact match. One answer is a proposed quantity or an explicit decline. The dates, accounts and quantities come from recorded transactions. The requests, evidence permissions, hit logs, label delays and withdrawals are simulated. This is a conditional task on products actually ordered. It does not evaluate demand for unseen items or the effect of executing a recommendation.

Use Daqing Chen's [Online Retail II](https://doi.org/10.24432/C5CG6D), UCI Machine Learning Repository, 2012, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). One account can represent multiple people. Repeated accounts are particularly active and can be wholesalers. No account, item name, purchased quantity, invoice or date from the workbook is distributed in the receipts. Only this study uses these accounts. The 72 fixed starting weights were learned from CLINC and dialogue records.

## Windows and filters

* Use the first worksheet from 1 December 2009 to 30 November 2010 inclusive. A calendar day with qualifying purchases is a session. An account needs six or more such days. Hash order establishes reproducible ordinals without using the identifier as a feature. Never permute time.
* Use the second worksheet from 1 January through 9 December 2011 only for scoring. Exclude December 2010 to avoid overlap and leave a gap. The parser requests rows from just the specified sheet. Both sheets share a public workbook and string table. The barrier is procedural.
* Require integer account and positive integer quantity, a numeric invoice identifier, a nonempty description, positive unit price and a product code of five digits with zero to two optional letters. Cancellations and refunds are outside the task. Collapse duplicates with identical account, day, invoice, product and units. Sum surviving units by account, day and product. Use the description at the earliest qualifying purchase time. Break equal timestamp ties using the lexicographically first normalized description. This explicit duplicate convention may merge legitimate repeat lines.
* Within a day rank items by the SHA-256 of the day ordinal and stock code. Keep up to 48 source items on an evidence day and 12 questions on any other day, irrespective of quantities. Sampling is retrospective at day end. It determines which requests enter the comparison. The answer to each request is independent of what else is sampled or ordered that day. Neither hash ranking nor day enters the query features. Descriptions are assumed available with the item code at request time.

## Learning and retirement

Take the first two to six complete triples of days per account. Day one supplies retrieval records, day two supplies fit requests, and day three supplies later independent validation requests. The next triple repeats the schedule. The item cue has a stock-code token prefixed by `sku` followed by the normalized name. One account has a private unscoped index. Earlier evidence days remain eligible. Fit and validation items never become retrieval sources. Each request uses twice its calendar ordinal as the logical time. Feedback arrives one tick later, before the next day's events. An index can hold future events internally but each search has a strict time cutoff.

Retain the primary prior, state features, nine programs, integer rewards, two-edit proposal budget, independent strict gate, top reader, logged success bit and provenance conventions. Validation losses exclude just the attempted quantity. Separate full-information replay supplies the true label for each surviving validation item. The later window is unavailable throughout adaptation. There are no additional audit purchases.

At the end of adaptation withdraw one complete evidence day. Enumerate **every** such day separately from the same starting state. A withdrawal also removes validation bits derived from the day. Compare list repair with fresh training, including observations, sufficient statistics, reverse indexes and feasible policies. Test the two previously specified shortcuts using either the actual citation or the formerly tested pair plus routing anchors. Selective projection must equal fresh compilation. A single unsupported citation or identified answer differing from the reference fails the implementation check.

## Outcomes and comparisons

For returning accounts evaluate up to three eligible later days with no learning or new sources. Report attrition and numbers of accounts, days, later items and repeated decisions. Average over an account's later items and eligible withdrawals, then equally over returning accounts. Report the gain in identification over requiring a unique policy, citation-only and tested-pair policy discrepancies, disagreement with full replay, task accuracy, incorrect emitted values, unanswered and explicit declines. Report three retention ratios of paired account-weighted rates. The main one conditions on a correct pre-withdrawal full-feedback answer and that quantity anywhere in surviving account evidence. A second requires a correct pre-withdrawal certified answer. A third additionally requires that the surviving quantity appear for the same item. All three require a correct post-withdrawal certified answer for retention. Raw event counts alongside these summaries have a different weighting. Use 5,000 paired bootstrap resamples of accounts with replacement. Intervals describe these histories. There are no independent order seeds in this follow-up.

Compare the initial policy (transfer), locally adapted full and partial policies, retaining the original rule, one-pass, first-round, fixed proposer, fixed harness, ungated optimization, BM25 and a domain-specific rule. The latter returns the most frequent surviving quantity for that stock code, falling back to the customer's overall modal quantity. Break ties by recency and identifier. All methods use the same surviving evidence days. A tie, loss or failure of the learned manager is a reportable result.

## Reproduce

Get the workbook from [UCI](https://archive.ics.uci.edu/dataset/502/online_retail%2Bii) or the [pinned mirror](https://github.com/DiogoRibeiro7/data/tree/c88031c88a04260a9c687f2cf2feb1a3bdf9856c/datasets/online-retail-ii). The command below uses the unmodified workbook from the mirror. The parser verifies the file against its registered SHA-256 before opening it. Start with the [base environment](run.md).

```sh
python -m pip install openpyxl==3.1.5
mkdir -p runs/retail
curl --fail --location --output runs/retail/retail.xlsx \
  https://raw.githubusercontent.com/DiogoRibeiro7/data/c88031c88a04260a9c687f2cf2feb1a3bdf9856c/datasets/online-retail-ii/raw/online_retail_II.xlsx
python -m study.retail adapt --jobs 3
python -m study.retail score --jobs 3
python -m study.retail_report --folder runs/retail --write
python -m study.retail_report
```

Adaptation and evaluation save one checked checkpoint per account. Rerun either command to resume. Scoring requires the identical complete logical adaptation digest from the published lock. The last command checks the released numerical tables without opening the workbook. The importer and the study operate locally. Only generated baskets appear in tests.
