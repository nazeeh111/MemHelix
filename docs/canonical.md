# A canonical form for a promotion gate

This is a read-only algorithmic follow-up to [paired replay](replay.md). It uses precisely the same log and attainable policies. It adds no training signal and does not change the frozen study. The original pair search remains an independently executable reference. The [new implementation](../memhelix/canonical.py) provides an alternative when many candidate policies share the same suffix behavior.

## Assumptions

For each reachable parent at a validation round the possible next states are its current policy and one deterministic proposal. A single test compares the sum of graders' integer contributions with a threshold. Each grader is used in only this round. These independent input coordinates may take different numbers of values. Each contribution attains every integer between its minimum and maximum. This last property follows here because a miss excludes only the logged answer and the remaining labels include a residual class. One coordinate can give at most three distinct scores. Conditioned observations are allowed.

Sort the finite answer classes in a common order within each judgment, or fix one order by first occurrence. All unmatched replies have the same score and share one class. Keep classes aligned for all parents, even when a particular parent ignores one. No probability distribution is needed.

## Which replies can a gate distinguish?

Subtract each minimum and shift the threshold. For a nonconstant gate write

$$G(x)=\mathbf{1}\!\left\{\sum_i f_i(x_i)\ge R\right\},\qquad
\operatorname{range}(f_i)=\{0,\ldots,w_i\},\qquad
1\le R\le W=\sum_i w_i.$$

For coordinate $i$, let $C_i(y)$ be the set of assignments of all other coordinates for which fixing $x_i=y$ makes the gate true. These sets are nested by score. The normalized rank of a reply among the distinct sets in increasing inclusion order is

$$a_i=\max(0,R-1-W+w_i),\qquad b_i=\min(w_i,R),$$

$$r_i(y)=\min(b_i,\max(a_i,f_i(y)))-a_i.$$

To see why, compare scores $t$ and $t+1$. One assignment separates them exactly when the other scores can sum to $R-1-t$. By the consecutive-range and independence hypotheses this is possible for every integer sum from $0$ to $W-w_i$. Thus all scores at the low end through $a_i$ are indistinguishable, as are all scores at or above $b_i$. Every consecutive step between those blocks matters.

Replacing a score by its clipped value changes no decision under any assignment of the other replies. Each clipped score itself occurs, so one can make these replacements one coordinate at a time. Subtracting the new offsets leaves the equivalent test

$$G(x)=\mathbf{1}\!\left\{\sum_i r_i(x_i)\ge R-\sum_i a_i\right\}.$$

**Uniqueness.** The gate's truth function alone determines each cofactor set, hence its ordered ranks. Normalized scores attain every integer from zero to their summed maximum. Two different nonconstant thresholds on the same ranks disagree on the smaller threshold sum. Therefore the rank vectors and shifted threshold are a complete invariant. The invariant is valid for this score family. Arbitrary weights with holes can violate the argument.

For example, two judges can both need to approve a promotion. Each may have three reply classes. Under one parent the three scores are $(0,0,1)$ with threshold 2 over both judges. Under another they are $(-1,0,1)$ with the same threshold. The first two replies never pass. Normalization reduces both tests to the same conjunction.

## From a gate to a history

At the terminal layer assign equal integer identifiers to equal projected outputs. Work backward layer by layer. A forced gate or a gate with equal child identifiers is a constant transition to one suffix function. Otherwise order the two child IDs, directing the test toward the larger ID. When necessary, complement the original strict margin test using $-\mathrm{margin}\ge0$. Intern the two IDs, the oriented rank vectors and the shifted threshold as a single key.

**Claim.** Two IDs in the same layer agree exactly when the corresponding policies give the same projected output for every common completion of the suffix.

The terminal claim is immediate. Assuming it at the next layer, fixing the present batch gives one of the next layer's functions of the remaining labels. A constant transition has one such function. A genuine split has exactly two. Equivalent suffixes must therefore use the same unordered child pair and, after orientation, must select the same child on each assignment. Gate uniqueness gives the same key. The converse follows by evaluation. The implementation compares complete keys even when their hash values collide. ID numbers have no meaning between different compilations.

Every varying coordinate of a nonconstant transition appears in the minimum fixed questionnaire. Any such coordinate can flip the gate. A common later completion then separates its two child functions. Conversely, along two histories differing at only one judgment the first divergence affecting the projection must use that judgment in a surviving split. Union the varying coordinates at all reachable nonconstant transitions. This is the same essential set as in the paired construction.

## Producing two explanations

Take a reachable prefix of a split containing the requested coordinate. Realize a sum of the other scores that makes the two replies pivotal. Each remaining subproblem compares distinct suffix functions.

* If the children have different sets of IDs, force a child present on only one side. Its sibling computation cannot reach that ID.
* With the same two children, different thresholds on identical ranks are separated by the smaller threshold sum.
* Otherwise some coordinate has two ordered replies in one ranking that tie or reverse in the other. Choose the other scores to make this pair pivotal for the first gate. The second gate cannot change in the same direction. At least one of the two resulting assignments takes the parents to different child IDs.

All required sums can be realized greedily because the normalized ranges are integer intervals starting at zero. To find an order disagreement, collect the smallest and largest second ranks in each bucket of the first. Compare adjacent buckets and then exchange roles. If no violation occurs, both rankings have identical ordered tie classes. Continue with a single common assignment at every later round. This constructs two full compatible worlds differing only in the original judgment. All labels supplied by the construction are hypothetical.

## Work and comparison

Let $P_t$ count reachable parents in layer $t$. Let $B_t$ be the sum of reply class counts in that layer. Once the policy graph, projected leaf values and reply classes are available, the expected time for dictionary interning and worst-case key storage are

$$O\!\left(\sum_t P_t(1+B_t)\right).$$

This counts unit-cost class and policy identifiers, full-key equality and ordinary expected hash table costs. With variable-width tuples also charge the widths of the policies read and the cost of computing and hashing the projected output at every leaf. Constructing the reply classes also reads the program outputs. One witness can be recovered with at most a scan of the graph and the row domains. The prefix reuses the precomputed residual reply to avoid repeated label searches. The policy graph itself can be exponential. This procedure neither counts all completions nor finds a minimum adaptive questionnaire in general.

[Ordered decision diagrams](https://doi.org/10.1109/TC.1986.1676819) also merge equivalent successor functions. Our [independent control](../study/diagrams.py) reads one variable at a time, caching residual integer margins, collapsing constant suffixes and interning equal child vectors. With fixed alphabet size and $m$ judgments per round it can visit order $m^2$ partial-margin states per split. A majority threshold has a quadratic band of nonconstant residual comparisons. Simple conjunctions can instead have a linear diagram. The new compiler preserves each whole gate as one transition. It only handles the consecutive-score family. The ordered control folds fixed votes into the initial margin and visits only the nonconstant band of possible prefix margins. Its cell count records exactly these iterations, with key interning counted separately. An earlier timing prototype iterated over forced margins as well. The released measurements use the improved control. The ranking code also reuses residual spellings during prefix construction after a review found repeated searches in the first version. These changes affect the auxiliary comparison only.

## Reproduce

The generated study uses the [complete trees](questionnaires.md), two parents with shared three-valued comparisons, and gates that reduce to the same conjunction despite different raw increments. Three rounds of timings rotate method order on constructed cases. Per call the timer includes construction of reachability and the fixed set. The original pair method additionally computes a common-assignment lower bound. A budget stop is recorded separately. The training-only check reconstructs all 147 primary histories at seed 11 under uniform withdrawal. It verifies the published policies, compares full-controller and first disputed pending targets, and replays a pair of witnesses whenever a judgment is essential. The later evaluation partitions are unnecessary. This extension was developed after the primary study and is separate from it.

```sh
python -m unittest tests.test_canonical
python -m study.compiler synthetic
python -m study.compiler training --data runs/public
python -m study.compiler synthetic --check
python -m study.compiler training --check
```
