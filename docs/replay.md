# What can still be decided after a withdrawal?

A store can lose a document and keep a rule it learned from the document. That rule can change answers to unrelated questions. Even perfect retraining can leave several possible rules if some validation outcomes were never observed. The aim is to establish which decisions survive both problems.

## Contract

The unit is one local workspace. Sources have immutable keys, clocks and explicit ancestry. A correction retires an old item and inserts an item at the current clock. A deletion closes transitively over declared dependencies. A logged hit or miss depends on the action's cited evidence. An independently supplied label may have separate dependencies. A query containing content copied from another item must declare that parent. There is no inference of authorship or hidden copies.

The reference experiment rebuilds on the remaining inputs. It keeps the observed requests, their issue times, their logged outcomes and their delivery epochs fixed. It does not resimulate how a user would have reacted if a different answer had appeared. A rollback truncates the number of training rounds, with today's valid sources and adjudications. The reference includes the frozen starting weights. All customer-specific learning comes after this point. Historical backups, old clients, model pretraining, forensics and indistinguishability against an adaptive observer lie outside the guarantee.

Each round has labeled fitting data and a separate group of development requests. Assign roles before observing feedback. A late delivery enters the first still-open round. Only cumulative fit counts and the current policy affect the deterministic proposal. Validation labels are used in one round, never fitted. A later adjudication can fill in a missing label in that comparison. A known error is retired and its corrected label enters the open round. Only present decisions use new information.

Each example has one latent correct class, which can be a deliberate decline. An independent truth or a logged hit identifies it. A logged miss excludes the logged class. Any other class is feasible, including one outside all programs' outputs. The completion domain is the Cartesian product across requests. This open-class model is deliberately conservative for a closed taxonomy. It is unsuitable for arbitrary binary rewards of interventions, preferential rankings, dependent unknown labels or a shared grading example in multiple rounds.

## Repairing every training effect

For query $i$ and program $j$, retrieve the first $k$ live sources in its scope, strictly earlier than the query, by an immutable item-local score and deterministic tie order. A program may also abstain. The fixed reader consumes only this list. The routing state can use all programs' lists. Programs are evaluated even if never selected. Learn integer rewards for each state and program, and validation margins for each ordered pair within a state.

**Claim 1.** After deleting a batch, drop directly invalid lessons. Refill each remaining program list containing a retired item at the original cutoff. Replace the entire observation, including the routing state, in the sufficient statistics for each affected query. Then rerun policy improvement. This equals a fresh reconstruction, including all reachable validation decisions.

A surviving list disjoint from the batch cannot be displaced by removing an item that ranked below it. Refilling all other lists recovers the complete input to every reader and router. Subtracting and reinserting whole observations restores every sufficient statistic. Update the reverse links, so induction gives the same result after further batches. A newly corrected item has a later timestamp and cannot displace a historical item. Corpus-level document frequencies, cross-record summaries without lineage, mutable identities and retroactive insertions invalidate this argument. Recompute those indexes fully.

A citation-only example uses a blue user assertion followed by a red offer. The incumbent returns the latest offer. A lexical candidate uses the earlier assertion and wins a fit and validation comparison on independent requests for blue. Deleting the blue assertion changes no incumbent citation. It removes the reason for the promotion. An independent label is retained in this example.

## Recovering decisions with missing feedback

On a reachable parent $p$ in round $t$, let $q$ denote its proposed revision. For a request with predicted classes $a,b$ and true class $y$, define

$$d(y)=1\{b=y\}-1\{a=y\}.$$

If both actions agree, the contribution is zero. Known labels give a singleton. Otherwise the interval is $[-1\{a \text{ possible}\},1\{b\text{ possible}\}]$ for distinct actions. Every integer between the endpoints is possible because the residual class achieves zero. Add the intervals within a round to obtain $[L,U]$. Retain the parent if $L\leq0$ is possible and the proposal if $U>0$ is possible. Strict improvement is required. A nonpositive upper bound rules out promotion. A nonpositive lower bound alone does not.

**Claim 2.** The terminal policy set is exact. An answer is identified precisely when every terminal policy returns it.

Each endpoint can be attained on a given edge. To extend a feasible prefix, assign that edge's development labels without changing its prefix. No later batch reuses them. The next proposal is determined by the retained state and fixed training counts, so paths merging at one policy have the same future. Induction gives both inclusion directions. The proof constructs a completion per path. It never assumes one completion realizes every edge at once. Agreement identifies an answer of the reference algorithm, which can still be wrong about the task.

With only a hit or miss for this very incumbent, disagreements can never have a strictly positive lower bound. A hit contributes minus one and a miss admits zero. A uniformly conservative adoption rule can therefore stop improving entirely. The logged action and a post-withdrawal incumbent need not coincide. The implementation uses the actual logged action.

## Which missing judgments can change an answer?

Fix a projection $g$ of the terminal policy, for example the policy itself or the answers to a given batch of requests. A missing judgment is **essential** if two compatible completions differing only in that judgment yield different $g$.

Use two simultaneous replays. At the terminal layer mark a pair of policies if their projections differ. At each earlier layer mark a pair if one common assignment for that round reaches a marked successor pair. Compute the possible pairs of integer comparison margins by starting at $(0,0)$ and adding each request's feasible paired contributions under the same label. For a request it suffices to try its four predicted actions, minus exclusions, plus a residual class, or its one known value. After $m$ judgments there are at most $(2m+1)^2$ margin pairs.

**Claim 3.** A missing judgment is essential if and only if on some reachable edge in its round, its margin varies, $L\leq0<U$, and the parent and candidate are marked as distinguishable at the next layer.

Necessity follows by following two completions that differ only at that request. The prefix is the same and the gate must branch differently. The common suffix witnesses the mark. Conversely, take a prefix reaching the edge. Write $[l,h]$ for the variable's interval. The sum of other margins can take every integer in $[L-l,U-h]$. It intersects $[1-h,-l]$ because $h>l$, $L\leq0$ and $U\geq1$. Pick one sum in the intersection, vary just this judgment between its two extremes, and append the common distinguishing suffix. This gives two complete witnesses differing in exactly the specified judgment.

Consequently the essential set is the unique smallest **fixed** list of questions guaranteed to identify $g$ under every reply. Omitting a member leaves its witnessing pair unresolved. If all members are answered, any two remaining completions are connected by changing one inessential coordinate at a time. The output never changes. In the worst case the number of policies is exponential in rounds. Counting comparisons of interned classes as unit operations and fixing the program vocabulary, for each reached pair of policies in a layer with $m$ validation examples, the margin calculation takes $O(m^3)$ time and $O(m^2)$ working cells in decision mode. Producing concrete witnesses requires additional space.

Comparing marginal sets of future answers can be misleading. Suppose the early decision selects A or B, both of which later propose C. A and B agree on the pending question, C disagrees. One later label already gives C a lead of one. One more unknown can turn that lead into a tie. If A and B predict the same value on this unknown, the early choice cannot matter. If they predict distinct feasible values, one common later label can make just one of them tie. Both cases have identical marginal sets of future answers.

## Adaptive questioning

The smallest worst-case cost for an adaptive strategy is zero at a singleton projection. Otherwise try an essential request, take one plus the maximum child cost over its feasible replies, then minimize across such requests. The product domain makes an inessential coordinate dispensable even to an adaptive strategy. An arbitrary fixed legal reply simulates that question without affecting the answer. The residual class covers all labels unmatched on possible comparisons. Conditioning cannot create a new reachable edge.

A lower bound counts the requests individually able to change the answer at the same completion where each unknown label matches no program. Any strategy has to query all of them along that completion's path. The essential set gives an upper bound. When these bounds meet the cost is exact. Otherwise the planner searches a bounded game tree and marks unfinished cases with the two bounds. A limit on the underlying policy graph or paired replay raises an error before planning. No heuristic certifies an answer.

The fixed and adaptive costs can differ. One early judgment chooses A or B. In the last round A needs to test the left judgment and B the right judgment to decide whether to move to C. The smallest fixed set has three elements. An adaptive strategy asks the first question and then exactly one of the other two.

The executable examples and a separate full enumeration oracle are in the evolution tests.
