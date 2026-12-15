# When can we price an adaptive audit exactly?

This analysis was designed after the [primary protocol](study.md) and after a constructed separation. It adds a read-only planning algorithm. The signed comparison rule, primary acquisition policies, downstream readers and reserved evaluation remain unchanged.

## A structural certificate

Use the [common-suffix test](replay.md) to compare two children as functions of the same future labels. A target $g$ can be one pending action, a batch of actions or the full terminal policy. Give distinct outputs distinct scalar codes. Count one unit per external judgment, regardless of the reply. The objective $D$ is the smallest possible **worst-case** cost over deterministic adaptive questioning strategies.

Start at the last round and work backward. Forced gates pass through their only child. Collapse a split when both children agree on every common completion. A constant leaf has empty support and cost zero. At a surviving split let $V$ be its set of variable comparisons in that round, $k=|V|$, and $S_0,S_1$ the supports of its two suffix functions. Every judgment is used in just one round. By the single-variable witness argument the support at this node is precisely $V\cup S_0\cup S_1$. A feasible upper bound is

$$U=k+\max(U_0,U_1).$$

Read all $k$ labels, follow the resulting branch and recurse. Asking one of those $k$ and recomputing cannot increase the remaining bound past $U-1$. Conditioning a label cannot introduce a split, separate two equal functions, or increase a descendant's variable count. At an already equivalent pair of children, the algorithm keeps the smaller upper bound.

Let $d$ be a lower bound on the largest multilinear polynomial degree of a binary restriction of the target. Such a degree lower-bounds $D$. To see this, restrict every relevant coordinate to two legal replies or fix it. A depth-$b$ questionnaire on these inputs gives a sum over its leaves of their output codes times path indicators. Each path indicator is a product of at most $b$ literals. Degree cannot exceed depth.

**A split costs degree $k$.** A variable comparison contributes two or three consecutive integer values. Each can be restricted to two consecutive values with a unit increment. If the original gate bounds are $L\leq0<U_g$, take the lower pair for every three-valued variable initially. Raise the pair for $\max(0,1-L-k)$ such variables by one. If $s$ variables have three feasible values then $U_g=L+k+s$, so there are enough pairs to raise. The resulting threshold is $1\{\sum x_i\geq r\}$ with $1\leq r\leq k$. The coefficient on the product of all $k$ variables equals

$$\sum_{j=r}^k(-1)^{k-j}\binom{k}{j}=(-1)^{k-r}\binom{k-1}{r-1}\ne0.$$

Fix any common suffix on which the children differ. Their output codes are then distinct, so the gate alone witnesses degree $k$.

**Combining levels.** Write $d_*= \max(d_0,d_1)$ and $a=|S_0\cap S_1|$. Compute

$$d=\begin{cases} k+d_* & d_*>a,\\ \max(k,d_*) & d_*\leq a.\end{cases}$$

Both children are reachable by fixing the gate. Thus their degree lower bounds carry over. If $d_*>a$, take a binary restriction witnessing that degree or higher in the stronger child. A monomial of that size uses at least one coordinate outside the other child's support. Its coefficient cannot cancel in $g_1-g_0$ under the same restriction. The gate variables are disjoint from all future ones, so $g=g_0+G(g_1-g_0)$ contains a nonzero product of this monomial with the gate's top monomial. If children are equivalent before reduction, one may take the larger degree certificate. No distribution over external replies enters the proof.

**Consequence.** If at every surviving split the two child supports are disjoint, $d=U$ by induction. These are read-once comparisons after reduction. The optimum is the maximum sum of variable counts along a reduced path. More generally the structural planner reports $[\max(d,P),U]$, where $P$ counts judgments pivotal at a common completion. It claims exactness only at equality. The paired graph search can still be large. The degree computation uses the graph and support sets and avoids enumeration of the questionnaire game.

## Why the overlap inequality is strict

A three-label example outputs $r$ if $x=1$ and $s$ otherwise. Two sequential suffixes under the initial split on $s$ compute $xr$ and $1-x+xr$. Both have degree two on the same two coordinates, and the common term cancels. Starting with $s$ can cost three judgments. Starting with $x$ costs two, which is optimal. The structural bound correctly reports the interval $[2,3]$. The test for a strict inequality prevents an incorrect claim of three. An executable example with partial overlap also exercises the case where the larger monomial does survive.

## A tight family

The classical complete read-once binary decision tree has $2^h-1$ relevant variables at depth $h$ (see [Chiarelli, Hatami and Saks](https://arxiv.org/abs/1801.08564)). The point here is that the **specified promotion mechanism can realize this function**, even with a single routing state and one edit per proposal.

Use $2^h$ arms numbered from zero, a flat prior, scale four and switching cost one. Number internal nodes in heap order from one. The initial arm zero represents the root. At node $i$, the arm for its left child is its current arm and the arm for its right child is the new arm $i$. In round $i$ one fit ballot rewards exactly arms $j\geq i$. Cumulative reward is $\min(i,j)$, so tie-breaking selects arm $i$. It has positive net gain over every reachable earlier arm.

A single validation ballot predicts `no` on the arm assigned to node $i$ and `yes` on every other arm. An external logger selected `no` and observed a miss. Only the path currently at this node can change. The label `yes` moves it right, and any unmatched label keeps it left. After the final round the pending action distinguishes a leaf reached by a left edge from one reached by a right edge. Every internal test is essential. Following the selected path uses $h$ labels and the read-once bound certifies that no strategy can guarantee fewer. A fixed questionnaire needs $2^h-1$. An adaptive binary decision tree of depth $h$ has at most that many distinct internal tests, giving tightness for two effective reply classes. Both the number of programs and the number of rounds grow. The deployed library has nine programs.

Run `python -m study.tree` to check depths one through six. For every leaf, fix just its path replies and prove all remaining completions give its target by set replay. The constructed function is a mechanism example. The gap is not an estimate of operational savings. The general bounded search in this illustration is limited to four relevant rows and 256 nodes.

## Supplemental empirical check

Before looking at the primary evaluation partitions, freeze this analysis and its implementation separately. Use the same 147 histories with seed 11 and each of the three removal interventions. No final query or label is used. For all twelve previously specified pending requests per intervention, measure identification and compute the fixed questionnaire and structural bounds for each disputed projection. Count exact certificates, read-once cases, strict worst-case savings proved against the fixed set and inconclusive intervals. Compare controller and action targets separately. For the first disputed request of each history and intervention, compare the planner to the primary bounded minimax search, including fallback and actual labels requested until resolution. The structural policy selects a question from the earliest nonredundant split using the same predetermined tie order, then replans after each reply. No claim of average-case optimality is made. The design excludes policies selected in response to later evaluation results. Report negative results even if the worst-case separation has no operational counterpart.

The degree lower bound uses the standard decision-tree polynomial method surveyed by [Buhrman and de Wolf](https://homepages.cwi.nl/~rdewolf/publ/other/tcs.pdf). The new claims here are the application to replay gates, the support-overlap certificate and the explicit embedding in a cumulative reward manager.
