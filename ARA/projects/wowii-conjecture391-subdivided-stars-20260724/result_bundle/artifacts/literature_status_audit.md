# Source and status audit

Audit date: 2026-07-24 (Asia/Hong_Kong).

## Official problem record

The official Written on the Wall II open-conjectures page at

<http://cms.dt.uh.edu/faculty/delavinae/research/wowII/open.html>

listed item 391 with status marker `O`.  The legacy HTML states the bound, up
to a duplicated less-than-or-equal sign and notation rendered through old font
tags, as

\[
\gamma_2(G)\le \rho(G)+1+\mu(G[D_2])+|E(G[D_{\ge3}])|.
\]

The HTML contains item 391 twice.  In the first occurrence, the accompanying
prose identifies `A_2` as the degree-two class and `T` as the
degree-at-least-three class.  In the second occurrence, it identifies `T` as
the degree-two class and `A_3` as the degree-at-least-three class.  The two
renderings therefore have identical semantic content despite the swapped
legacy letters.  The manuscript renames the classes \(D_2\) and
\(D_{\ge3}\) throughout.

In both occurrences catalogue `p(G)` is manuscript \(\rho(G)\), and the
symbol-font `m` is the matching number \(\mu\).  The duplicated `<=` entity
in the first occurrence is normalized to one relation symbol.
Byte-for-byte source captures are archived as
`wowii_open_20260724.html` and `wowii_menu_20260724.html`.  Their SHA-256
digests are respectively
`33fe3f78d9430bc5e3154f106322d87c2f86bf4be23921797a77945c3127d634`
and
`ea3d26e1090ab5645f14eca7f8cf775d442923c3cb8c0df6c0b9eee9ef1de7d4`.

The catalogue menu at

<http://cms.dt.uh.edu/faculty/delavinae/research/wowII/menu.htm>

reported `last update 7/23/26`, 212 open items, and 275 resolved items when
accessed.

A live recheck on 2026-07-25 again returned item 391 with status `O`, in both
legacy renderings, and the menu still reported `last update 7/23/26`.  The
byte-for-byte evidence files in this bundle remain the immutable 2026-07-24
captures identified above.  This recheck is time-sensitive and, like the
bounded search below, is not a priority certificate.

## Closest published bound

E. DeLaVina, C. E. Larson, R. Pepper, and B. Waller, “Graffiti.pc on the
2-domination number of a graph,” *Congressus Numerantium* 203 (2010), 15--32,
defines the path-covering number and proves as Theorem 17 on journal page 22
that every connected graph satisfies

\[
\gamma_2(G)\le \rho(G)+\mu(G).
\]

The author-hosted paper was checked at
<https://math1um.github.io/Research/r07.pdf>, and the volume metadata was
cross-checked against
<https://combinatorialpress.com/cn/vol203/>.
The paper's standing assumptions are finite simple graphs.  Its path cover is
the same partition into vertex-disjoint paths used in the manuscript, and
the proof of Theorem 17 explicitly handles a singleton cover path.  Thus its
hypotheses and convention match those used for the degree-crossing corollary.

## Bounded novelty screen

Exact-title, exact-formula, parameter-combination, and conjecture-number
searches were made against the official WOWII pages, Crossref bibliographic
fields, zbMATH Open, and web indexes restricted to OpenAlex, Semantic Scholar,
Crossref, and Google Scholar.  The later literature checked explicitly
included the 2012 survey of Chellali--Favaron--Hansberg--Volkmann,
Desormeaux--Henning--Rall--Yeo's 2014 tree theorem for the different
annihilation-number conjecture, Bujtás--Jaskó's 2018 minimum-degree bounds,
and Hua's 2024 unicyclic theorem for the annihilation-number conjecture.
None states the path-cover/degree-class expression of item 391.

No prior resolution of item 391 or occurrence of the graph6 record `DBc` in
connection with this conjecture was found.  The public MathSciNet interface
did not permit complete result inspection without subscription access, and
OpenAlex and Semantic Scholar direct API requests were rate limited, so a
complete citation export was not obtained.  The full query, named-work, and
limitation record is archived in `literature_database_audit.json`.  This
negative result is preliminary: it is not an exhaustive database search, is
not a priority certificate, and should be rerun immediately before public
submission.
