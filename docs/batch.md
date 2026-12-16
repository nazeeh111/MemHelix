# How much feedback does a queue need?

This is a secondary mathematical and software study. The starting point was the four unresolved random-withdrawal request bounds in the published structural comparison. Those outcomes were known before this extension. This analysis reuses the training histories and the twelve pending requests per history. It never reads the final evaluation questions, fits a controller or changes an approval rule. It is separate from the [registered structural analysis](questionnaires.md).

## Comparison

Use all 147 histories at seed 11 and all three removal conditions. Check the original set of feasible controllers and the original structural bounds against the published archive. Evaluate three targets on the same graphs.

1. Identify the complete controller.
2. Identify each disputed pending decision separately, with the same ordering and no answers revealed.
3. Identify the ordered tuple of all twelve pending decisions. A single missing validation label can affect several pending answers. Treat obtaining it as one unit of cost.

A label is essential to the tuple if and only if it is essential to at least one coordinate. Each witness for one coordinate distinguishes two tuples. Conversely, tuples that differ anywhere have such a coordinate. The joint fixed cost is therefore the cardinality of the union of the individual essential sets. The sum of their individual sizes counts repeated work. Compare the joint adaptive bounds to the joint fixed cost. Distinguish a strict worst-case saving from a realized saving under any distribution of replies.

## Quantities

Start with the existing support-overlap bound and the common-assignment lower bound. Compute the exact product-space degree of each nonconstant target using a pair of canonical replay graphs, integer threshold accumulators and a formal resampling parameter. Combine the degree with the old lower bound. Where a gap remains, try one step of the minimax recurrence using bounds on each child. Use a cap of 256 possible first-question replies in total for this step. The same calculation may only strengthen the bounds or leave them unchanged.

Report unresolved intervals as such. Count exact certificates before and after each step, strict savings against a fixed audit, and examples where the most expensive adaptive path may be as long as the fixed list. Count targets and histories separately. Use paired bootstrap intervals over the original seed-11 history clusters for the mean changes in queue size under random withdrawal. Measure computational work and CPU, wall time and process memory. Verify the algorithm against exhaustive truth tables, including cases where a suffix cancels and cases in which polynomial degree is smaller than the exact adaptive cost.

This is a calculation on a fixed, finite replay graph. The formal parameter is used to read polynomial coefficients. It does not estimate a distribution of human judgments. No information about a pending answer’s correctness or the true costs of obtaining feedback enters the calculation.
