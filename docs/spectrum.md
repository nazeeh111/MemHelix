# A degree bound when validation histories overlap

A validation label can matter on both sides of a disputed comparison. The [support bound](questionnaires.md) is deliberately conservative when the child functions involve many of the same labels. The [new calculation](../memhelix/spectrum.py) recovers the polynomial degree of the actual answer map, including any cancellations, without enumerating completions. This tightens a lower bound on the smallest achievable worst-case number of questions. The degree need not equal that number.

The mathematical ingredients are established. For background see Ryan O’Donnell, [Analysis of Boolean Functions](https://arxiv.org/abs/2105.10386), especially Sections 2.4, 8.1 and 8.3, and Buhrman and de Wolf on [decision-tree complexity](https://homepages.cwi.nl/~rdewolf/publ/other/tcs.pdf). Spectral computations using decision diagrams also have precedent, including [Janković, Stanković and Drechsler](https://doi.org/10.1109/12.908990). The construction here propagates the agreement polynomial through pairs of rank-normalized historical comparisons and combines it with a planner for the same learning procedure.

## Why degree bounds a questionnaire

Compile a [canonical replay graph](canonical.md) for a policy, one answer or a tuple of answers. Remove coordinates the compiler proved irrelevant. Each remaining missing judgment $i$ has $q_i$ legal reply classes, including one residual class for unmatched replies. These sets are finite and independent. Give every class equal weight. This choice has full support and is used for the proof alone.

Let $g$ return the requested output. Write $F(x)=e_{g(x)}$ for its unit vector, with a distinct basis vector for each possible output. Define the degree to be the least $d$ such that $F$ is a sum of functions of at most $d$ coordinates each. In each coordinate choose an orthonormal basis for the uniform measure beginning with the constant 1. Tensor products of these bases give an orthogonal expansion of $F$. Its degree is the largest support size of a nonzero coefficient. Indeed, a function of a given subset only has basis terms supported inside that subset. Conversely a basis term depends only on its support.

Every path to a leaf of a decision tree gives a product of indicators of the queried replies. Summing the products times leaf output vectors recovers $F$. Thus a tree using at most $D$ queries has degree at most $D$. Any scalar coding followed by a restriction to two or fewer replies per coordinate preserves the upper bound on degree, since neither operation can enlarge the subsets used in the sum. In particular the [overlap lower bound](questionnaires.md) on restricted degree cannot exceed this vector degree. A separate lower bound from simultaneous pivotal judgments can exceed it.

## Recovering the degree with integers

Take independent uniform replies $X$. Make $Y$ by independently copying $X_i$ with probability $z$ and otherwise drawing a fresh uniform reply. Define $M=\prod_i q_i$. The scaled agreement polynomial is

$$P(z)=\sum_{x,y:g(x)=g(y)}\prod_i\bigl(1-z+q_i z\mathbf 1[x_i=y_i]\bigr)
=M^2\Pr[g(X)=g(Y)].$$

The probability interpretation is for $0\le z\le1$. A nonconstant local basis function has zero mean, so conditional resampling multiplies it by $z$. Independence and orthogonality give

$$P(z)=M^2\sum_\alpha \|\widehat F(\alpha)\|^2 z^{|\operatorname{supp}\alpha|}.$$

These are polynomial identities. Every coefficient is a nonnegative integer by the two expressions together. Their sum $P(1)$ is $M^2$, so each is strictly smaller than $B=2^{\operatorname{bitlength}(M^2)}$. Evaluate once at the integer $B$, allowing negative intermediate terms. Base-$B$ digits of the result are exactly the coefficients. The largest nonzero index gives the degree. This last evaluation has no probability interpretation. If there are no essential coordinates the degree is zero.

## Paired margin computation

Start a pair of copies at the initial compiled node with weight one. In each layer, for each reached node pair, keep a map from two partial rank sums to signed weights. Cap each sum at its threshold because all normalized scores are nonnegative. A constant transition has threshold and ranks zero, and its two children coincide. For judgment $i$, let $n_u$ and $n'_v$ count reply classes attaining ranks $u$ and $v$ on the two sides. Let $n_{uv}$ count the classes giving both ranks when the very same reply goes to both sides. The weight of the increment pair is

$$n_un'_v + B(q_i n_{uv}-n_un'_v).$$

This sums all ordered reply pairs in the corresponding cell. The joint counts require an aligned reply order, which the canonical compiler supplies. After the batch, route each cell to its two selected children and add equal pairs. After the final layer sum only weights of pairs with equal output identifiers. Induction on the processed coordinates gives $P(B)$ because each step distributes the next kernel factor exactly once. Equal node identifiers at a given layer represent equal suffix functions for every assignment. Therefore merging them retains the weighted sum even when intermediate weights are negative.

Given a compiled questionnaire, preprocessing scans all validation rows once, including known and irrelevant rows, plus one pass over layers. For a layer with $p$ compiled nodes and $b$ essential rows, there are at most $p^2$ node pairs. Each pair uses at most $(2b+1)^2$ partial margin cells and at most nine rank pairs per row. The layer uses $O(p^2(1+b^3+\sum_i q_i))$ integer operations, including reading rank vectors. The sum is over retained rows in that layer. The replay graph itself can be exponentially large. Earlier coefficients can cancel. Even for $B$ outside the probability range each partial sum has magnitude at most $M^2 (2B)^m$ for $m$ essential coordinates. This follows by multiplying the sums of the absolute kernel entries, at most $2Bq_i^2$ per coordinate. Thus arithmetic uses $O((m+1)(1+\log M))$ bits. The implementation caps the encoded result width, transition count and state or margin map size. A cap returns no degree. The planner can still use its independently proven bounds.

## One more step when needed

Combine the degree and structural lower bounds by taking the larger. When a gap remains and there are at most 256 first-question replies across all essential questions, try every first question once. For each reply, condition the label, recompute both bounds and stop there. For nonconstant $g$, the identity

$$D(g)=1+\min_{i\ \mathrm{essential}}\ \max_y D(g\mid x_i=y)$$

allows substitution of child lower or upper bounds on the corresponding side. Asking an irrelevant question first cannot improve the worst case, since fixing one answer would remove the question and still solve the original problem. Keep the strongest lower bound and cheapest attainable upper bound. If the latter improves, return the first question that attains it. The recipient must replan after the real reply or any edit. Cost guarantees assume no other changes to the problem while acquiring replies. A reply to one queue applies to every request that depends on it.

## Three examples to check

The [executable tests](../tests/test_spectrum.py) include three distinct situations.

* Three-bit majority has degree and depth three. Its two child supports coincide, and no assignment makes all three inputs pivotal. The earlier lower bound is two.
* The predicate that three bits are not all equal has degree two, yet it requires three questions in the worst case. At the all-zero input, every bit is pivotal. Both examples use a constructed manager with seven routing states, three arms and a four-edit budget.
* The function that returns $r$ if $x=1$ and $s$ otherwise has degree two. A chronological path can spend three questions. The one-step rule certifies the optimal two by asking $x$ first.

An independent small-case check explicitly retrains on every completion. For each subset of coordinates forced to be shared it counts pairs with equal outputs. Expanding those counts in powers of $z$ checks every coefficient. Independent minimax recursion checks the resulting depth interval. Run `python -m unittest tests.test_spectrum -v` from the project root.

## Check a nineteen-question lower bound directly

The four original random-withdrawal requests on which the structural calculation left an interval were all in generated history 22. These cases motivated the analysis. In the stored example 28 missing labels are individually essential. The earlier upper bound supplies an adaptive strategy costing at most 19. An explicit binary restriction proves that no strategy can guarantee 18.

The [witness](../evidence/parity.json) gives 19 rows as tuples of round number, position in the round’s judgments sorted by ID, and two legal reply indices. All indices start at zero. Index zero on an unknown row is the residual class. Subsequent indices follow the first occurrence of each prediction, skipping the excluded label. Unselected unknowns take their residual class. Known labels stay fixed.

```sh
python -m study.parity
```

The [verifier](../study/parity.py) regenerates the records and directly replays the learning rule on all 524,288 assignments. It groups assignment IDs by policy to evaluate them together and checks that every ID appears exactly once at the end. For each of the four requests, one output has 9,110 even and 9,100 odd assignments. At depth at most 18, every leaf leaves some bit unfixed. Flipping it pairs even and odd assignments at that leaf without changing the output. The observed difference of ten rules out such a tree.

The same restriction certifies the controller and the joint queue. A separate four-bit example for generated history 30 uses 16 assignments. A longest path through a compiled graph suggested these restrictions. Such a path need not supply a successful restriction in general. The verifier uses the stored reply pairs directly and checks the independent upper bound. No external model or corpus is needed.

## When the longest path fails

Across the five permutations and three removal conditions, the structural calculation left 36 open intervals in eleven cases. For ten of the cases the path heuristic supplied a successful binary restriction. In generated order history 2 at seed 71, the selected 25 reply pairs gave equal counts for every policy. Another choice of pairs was necessary.

For each missing judgment, take the residual class as a baseline. Expand the vector output in the product of local bases consisting of one and the indicators of each nonbaseline reply. This basis need not be orthogonal. The highest support size remains the minimum degree because a function depending on a subset uses only basis terms inside that subset.

Suppose the degree is $d$. At the next coordinate, first try fixing the baseline. If this retains degree $d$, keep the restriction. Otherwise every surviving degree-$d$ product uses that coordinate. Some nonbaseline indicator occurs in one. Retaining only its reply and the baseline preserves the product. Try these pairs until a degree test succeeds. Each step deletes terms. Every coordinate retained in two-valued form must therefore belong to every final top product. Exactly $d$ coordinates remain. The top binary coefficient is a signed parity sum, so the certificate has a nonzero component. In the implementation, other predictions at the restricted judgment are represented by a single excluded value. They cannot win on either selected reply. This transformation is only for the mathematical test and never changes the live ledger.

The [restriction verifier](../study/cubes.py) independently recomputes cumulative fit rewards, edit choices and validation margins. Given a current policy and a round, the margin on the selected binary replies is an integer offset plus the sum of one increment for each high bit. For each possible assignment to this round, route the counts of even and odd assignments from the preceding rounds to the appropriate next policy, swapping the counts for an odd number of high bits. The calculation enumerates one round at a time. The two counts sum to the exact number of assignments represented, regardless of how many share the same policy.

Run `python -m study.cubes` on the distributed [numeric records](../evidence/restrictions.json). This checks all 36 lower bounds against the earlier upper bounds. It verifies signed counts from the supplied comparisons. Reconstructing the comparisons and the assignment of policies to output groups requires the pinned sources, using the [reproduction commands](run.md#resolve-pending-requests-together). The separate [Laurent polynomial calculation](../tests/test_restrictions.py) multiplies signed vote factors and checks every reported imbalance. A nonzero witness for one projected output need not work for another. Every claim in the released data was checked on its own output groups.
