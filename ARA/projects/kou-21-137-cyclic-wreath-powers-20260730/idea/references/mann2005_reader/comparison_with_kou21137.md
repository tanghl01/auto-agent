# Mann (2005) compared with the KOU-21.137 manuscript

Date: 2026-07-30  
Mann source: user-provided, hash-verified 21-page PDF  
KOU manuscript: *Power-Value Closure in Prime Cyclic Wreath Products: An
Exact Criterion and a Minimum-Order Exponent-Eight 2-Group Classification*

## Bottom line

Mann (2005) is relevant prior work on the stronger, section-wise notion of a
power-closed \(p\)-group. It does **not** state the KOU manuscript's
single-group raw-value closure criterion for \(A\wr C_p\), its finite
Camina/semi-extraspecial seed classification, or its minimum-order
classification.

The terminology distinction is decisive:

- Mann calls \(G\) power-closed when, in **every section** \(H/N\) of \(G\),
  a product of \(p\)-th powers is again a \(p\)-th power
  ([p.3 S026](paper.md#S026)).
- The KOU manuscript asks only whether the raw value set
  \(\{g^p:g\in G\}\) is a subgroup in the **displayed group \(G\)**. It does
  not quantify over all subgroup quotients.

Thus Mann's property implies the KOU property for \(G\), but the converse is
false. The KOU minimum examples provide explicit witnesses to that failure.

## Claim-by-claim comparison

| Topic | Mann (2005) | KOU-21.137 manuscript | Relationship |
|---|---|---|---|
| Basic object | Section-wise power closure ([p.3 S026](paper.md#S026)) | Raw \(p\)-power value set in one group; the distinction from the generated verbal subgroup is explicit in the introduction and abstract | Different quantifiers and different objects |
| Exact 2-group test | A 2-group is power-closed iff every 2-generator subgroup is ordinary metacyclic or has a cyclic maximal subgroup ([p.11 S130](paper.md#S130)) | Exact iff criterion for \(\mathcal V_p(A\wr C_p)\) to be a subgroup, in terms of \(\mathcal V_p(A)\), \(A'\), and conjugacy classes | Neither theorem implies the other as an iff classification |
| Exponent at least 8 | A power-closed 2-group must satisfy one of three structural alternatives ([p.17 S210–S215](paper.md#S210)) | Classifies the minimum groups whose own square-value set is a nonabelian subgroup | Mann assumes the stronger section-wise property |
| Wreath products | Uses particular wreath products as boundary or exclusion groups for generator-rank classes ([p.3 S027–S028](paper.md#S027), [p.7 S072](paper.md#S072)) | Treats arbitrary seeds \(A\) in \(A\wr C_p\), derives the full raw-value formula, and proves an arbitrary-group closure criterion | Mann contains no arbitrary-seed value-set formula or closure criterion |
| Finite structural synthesis | Generator-rank classes \(M_s,A_k\), monotone groups, powerful/regular groups | Finite Camina/Frobenius branches; semi-extraspecial characterization at \(p=2\) | Different classification problems |
| Minimum order | No minimum-order classification for closed, nonabelian raw square sets | Minimum \(128\); exactly \([128,i]\), \(928\le i\le937\) | Not present in Mann |
| Central lifts | Not treated | Common quotient \([64,138]\), ten stem central lifts, \(6+4\) parameter orbits | Not present in Mann |

## Direct audit of the ten KOU minimum examples

The accompanying GAP program
[`check_mann2005_power_closed.g`](../../../analysis_reports/check_mann2005_power_closed.g)
enumerates conjugacy classes of subgroups and all normal quotients for each
\(\operatorname{SmallGroup}(128,i)\), \(928\le i\le937\). For every section it
reconstructs the raw square-value set and tests multiplicative closure.

The complete transcript is
[`mann2005_power_closed_check.txt`](../../../analysis_reports/mann2005_power_closed_check.txt).
It records:

- all ten groups have exponent \(8\), nilpotency class \(4\), derived subgroup
  of order \(16\), centre of order \(2\), and a closed raw square-value set in
  the group itself;
- none of the ten is power-closed in Mann's section-wise sense;
- groups \(928\)–\(934\) and \(936\) contain a section isomorphic to
  \(\operatorname{SmallGroup}(16,3)\) whose three square values are not closed;
- groups \(935\) and \(937\) have the corresponding witness
  \(\operatorname{SmallGroup}(16,4)\).

This is a strict-separation certificate:

\[
\{\text{Mann power-closed 2-groups}\}
\subsetneq
\{G:\{g^2:g\in G\}\text{ is a subgroup}\}.
\]

In particular, even the two ordinary wreath-product endpoints
\([128,928]\) and \([128,937]\) fall outside Mann's stronger class.

## Consequences for novelty and citations

1. **The previous Mann full-text blocker is resolved.** The paper should no
   longer say that only Mann's abstract and metadata were available.
2. **Mann must be cited more precisely.** The manuscript should cite the
   definition on p.319, Corollary 6 on p.327, and Theorem 16 on p.333.
3. **The principal novelty claims survive.** No theorem in the full text gives:
   - the arbitrary-seed prime-cyclic wreath criterion;
   - the fibre-product description of the proper value subgroup;
   - the finite five-branch seed theorem;
   - the semi-extraspecial/bent-square mechanism;
   - the order-\(128\) ten-group classification or central-lift orbits.
4. **Mann (2005) is contextual, not a proof dependency.** Its results clarify
   the hierarchy of closure notions but are not used to prove the KOU
   manuscript's main theorems.
5. **Bennett (2012) remains the only unresolved full-text comparison** among
   the two previously inaccessible sources.

## Verification boundary

The source text was extracted from a selectable-text PDF and the controlling
statements on pages 319, 327, and 333 were visually checked against page
images. Some mathematical glyphs in the PDF text layer are mis-mapped; the
page images, not the extracted glyphs, control the comparison. The GAP audit
uses GAP 4.12.1 and SmallGrp 1.5.3 and is an internal computational check, not
external replication.
