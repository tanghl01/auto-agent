# Reference Verification, Relevance, and Format Audit

Audit date: 29 July 2026  
Bibliography entries: 12  
Entries cited in the manuscript: 12  
Uncited entries: 0

Every entry was checked against an official publisher/record page or the
identified first-party online resource. Neither reviewer requested a specific
additional reference.

## What changed, and why the reference list is not wholly highlighted

The submitted bibliography contained 10 records; the revision contains 12.
The changes fall into three distinct groups:

- Eight submitted records identified the correct works. Their core
  bibliographic data were retained, while author initials, capitalization,
  journal abbreviations, first-citation ordering, DOI fields, or fuller
  proceedings metadata were normalized for the official MDPI style. These
  non-substantive formatting and completeness changes remain black in the
  marked manuscript.
- Two submitted records contained materially incorrect publication metadata:
  `rosen2013wolstenholme` and `sunye2025beukers`. The corrected fields are red
  in the marked manuscript.
- Two records are new. `chen2026a357513software` identifies the immutable
  Zenodo reproduction package added during revision.
  `kutal2026a357513` identifies the stronger exact classification posted while
  this manuscript was under review. Both records are red in the marked
  manuscript.

An earlier comparison expanded the old `plainnat` and new MDPI-generated
bibliographies before differencing. Because the two styles reorder and
rewrite nearly every entry, that mechanical comparison made almost the entire
reference list appear changed. It did not mean that almost every cited work
was wrong. The current marked manuscript separates substantive bibliographic
corrections from style-only normalization.

## Entry-by-entry verification

| Citation key | Verified record and manuscript role | Verification source | Result |
|---|---|---|---|
| `oeisA357513` | OEIS entry A357513; identifies the source sequence and the originally posed finite-exception conjecture. The current entry states that the general conjecture is proved and gives Kutal's exact exceptional-prime criterion. The access date is 29 July 2026. | [OEIS A357513](https://oeis.org/A357513) | Verified, updated, and normalized |
| `formalConjecturesA357513` | Google DeepMind `FormalConjectures/OEIS/357513.lean` at immutable proof-snapshot commit `879bf...`; identifies the machine-readable A357513 family and the \(k=1\) convention. The 3.6 KB source inspection copy archived with the Lean project is separately byte-identical to the initial public A357513 commit `9dcb...`, as recorded in `FORMALCONJECTURES_SOURCE_AUDIT.md`; the two commits are not conflated. | [Cited proof snapshot](https://github.com/google-deepmind/formal-conjectures/blob/879bf00811ed2e504511fe6f78b59605fddcfa31/FormalConjectures/OEIS/357513.lean) and [archived-source commit](https://github.com/google-deepmind/formal-conjectures/blob/9dcbcfabb8e94866f6a83418c0707a3dc7c25f7f/FormalConjectures/OEIS/357513.lean) | Verified; immutable roles distinguished |
| `osburnsahu2009aperylike` | R. Osburn and B. Sahu, *Advances in Applied Mathematics* **47** (2011), 631--638; comparison with integer-valued Apéry-like supercongruences. | [DOI 10.1016/j.aam.2011.03.002](https://doi.org/10.1016/j.aam.2011.03.002) | Verified; DOI and journal abbreviation added |
| `straub2014multivariate` | A. Straub, *Algebra & Number Theory* **8** (2014), 1985--2008; comparison with multivariate coefficient/rational-function supercongruences. | [DOI 10.2140/ant.2014.8.1985](https://doi.org/10.2140/ant.2014.8.1985) | Verified; DOI and journal abbreviation added |
| `mccarthy2011binomial` | D. McCarthy, *Integers* **11** (2011), Article A37; neighboring binomial--harmonic identity method. The original journal article number is retained rather than later database pagination. | [DOI 10.1515/INTEG.2011.061](https://doi.org/10.1515/INTEG.2011.061) and [Integers volume 11 contents](https://math.colgate.edu/~integers/vol11.html) | Verified; DOI added |
| `rosen2013wolstenholme` | J. Rosen, *International Journal of Number Theory* **9** (2013), 2033--2052; supports the multiple harmonic-sum context. | [DOI 10.1142/S1793042113500735](https://doi.org/10.1142/S1793042113500735) | **Corrected:** the previous 2015, 11(6), 1863--1879 metadata was wrong |
| `sunzhao2009harmonic` | Z.-W. Sun and L.-L. Zhao, *Colloquium Mathematicum* **130** (2013), 67--78; supports the higher harmonic-number congruence context. | [DOI 10.4064/cm130-1-7](https://doi.org/10.4064/cm130-1-7) | Verified; DOI and journal abbreviation added |
| `sunye2025beukers` | Z.-H. Sun and D. Ye, *Results in Mathematics* **80** (2025), Article 143; comparison with Beukers-type methods for products of three binomial coefficients. | [DOI 10.1007/s00025-025-02451-0](https://doi.org/10.1007/s00025-025-02451-0) | **Corrected:** the previous 2026 *Journal of Number Theory* 280, 88--112 record was not this paper |
| `kutal2026a357513` | O. Kutal, *Prime-power congruences for odd-exponent binomial sums*; directly proves and Lean-formalizes the exact criterion \(p^4\mid u_m(p-1)\) iff \(p-1\nmid2m+4\) or \(p\mid2m+7\). The citation is pinned to commit `59c677d...`; Git history and the OEIS link independently identify the repository and its 18 July 2026 first appearance. | [Permanent GitHub commit](https://github.com/TheSil/A357513_conjecture/tree/59c677df3563c4c506dfafcdf45237475140bb86) and [OEIS A357513](https://oeis.org/A357513) | **New, verified first-party record; stronger direct result disclosed** |
| `deMoura2021lean` | L. de Moura and S. Ullrich, CADE 28, LNCS 12699 (2021), 625--635; documents Lean 4. | [DOI 10.1007/978-3-030-79876-5_37](https://doi.org/10.1007/978-3-030-79876-5_37) | Verified; editors, series, volume, publisher, location, pages, and DOI completed |
| `mathlib2020` | The mathlib Community, CPP 2020, 367--381; documents the formal mathematics library used by the artifact. | [DOI 10.1145/3372885.3373824](https://doi.org/10.1145/3372885.3373824) | Verified; converted from an incomplete arXiv-only entry to the published proceedings record |
| `chen2026a357513software` | Z. Chen, Q. Wang, and Y. Feng, Zenodo version 1.0.0; identifies the exact manuscript-specific Lean 4 formalization and reproduction package, including its raw clean-build log, primary MIT license, and retained third-party Apache-2.0 notice. | [Version DOI 10.5281/zenodo.21661682](https://doi.org/10.5281/zenodo.21661682) | **Published and verified:** Zenodo lists both MIT and Apache-2.0 and maps their scope in the public Notes; the public 187143-byte download has MD5 `faddd431d8fb18796fe0834ae4ba7a73` and SHA-256 `995a45bbf447f64efdc7960916d6d06ead926a1dffbdcd18e23f27bc00e0c1c2` |

## Journal-format check

- `Mathematics` is not one of the MDPI journals assigned APA or Chicago
  references; the current MDPI template therefore assigns it the ACS numeric
  format.
- The source now uses the official MDPI bibliography style copied from the
  current template as `Definitions/mdpi.bst`, rather than `plainnat`.
- Journal titles are supplied in standard abbreviated form, publication years
  and volumes are rendered in the MDPI ACS layout, references follow first
  citation order, and DOI links are emitted by the official style.
- The compiled list contains 12 resolved references, with no undefined or
  uncited entry.

## Relevance conclusion

All 12 references have a concrete role in the revised manuscript. Three
first-party online records identify the original source, the pinned
FormalConjectures source, and Kutal's subsequent exact classification; six
mathematical articles delimit the neighboring supercongruence and harmonic-sum
literature; two formal-method publications document Lean 4 and mathlib; and
the Zenodo software record identifies the exact reproducibility object used in
the paper. No citation is retained merely for general background or to inflate
the bibliography.
