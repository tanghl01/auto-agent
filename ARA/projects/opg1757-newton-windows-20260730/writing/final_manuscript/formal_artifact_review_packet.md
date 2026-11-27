# Formal artifact review packet

## Status and boundary

This packet makes the proof-support files available to a manuscript reviewer.
It does not claim machine-checked formalization. The infinite statements are
proved by the identities and bounds in the manuscript and the human theorem
sources. Exact programs have two bounded roles: reconstruct finite symbolic
identities and close explicitly listed residual parameter sets.

The manuscript proves neither all Newton coefficients, the full
complete-split Rayleigh inequality, nor OPG-1757.

## Direct reviewer access

Zenodo version 1.1.0 is published, not a draft. The landing page
<https://zenodo.org/records/21712313> permits anonymous download of the
complete `opg1757_support_v1.1.0.zip` and its `.zip.sha256` sidecar; no
author action, repository account, or private link is required. The public
ZIP SHA-256 is
`ecd922e6a66e6ab2ff8c5a818264e47de551923829de0728f9eed2ee24272a9b`.
The exact downloaded ZIP was unpacked in a clean directory and its
`bash replay_all.sh` command returned manifest `PASS`, 5 reduction tests,
42 endpoint tests, and a 19-claim audit `PASS`. Thus reviewers receive the
authenticated certificate files and verifiers themselves, not only hashes
or reported test counts. The manuscript source additionally carries the
50-file authenticated review subset under `supplement/`.

## Exact reduction chain

1. The core-partition transfer has
   `U_s=(1+s beta) I+N_s`, with `N_s^s=0`.
2. The normalized alpha-squared Rayleigh layer is
   `P_s^(2)=sum_k binom(v,k) B_k`.
3. For fixed pages,
   `D_k=(H_1^(k))^2-H_0^(k)H_2^(k)`.
4. The unique four-edge obstruction gives
   `D_k=2k(k-1) beta^4 (1+k beta)^(2s-2k-2) K_k`.
5. Marking the union of the active page labels gives
   `P_s^(2)(k)=sum_{j=2}^k binom(k,j) B_j`; binomial inversion yields
   the displayed alternating formula for `F_k`.
6. At spoke degree `2k`, overlap is impossible and every active page
   collapses to a labeled complete-graph edge. The page-order factors
   give `binom(k,j) j! (k-j)!=k!`, proving the determinant extraction.

The manuscript now states every object, normalization, stable range, and
small-boundary interpretation explicitly.

## First-seven exact certificate

For fixed depth `r`, the complete forward difference is

```text
2 a_(k,q0+r)/(k-2)!
 = sum_{j=0}^r (-1)^(r-j) binom(q0+r,r-j)
   C_(t0+2j)(n0+j),
```

where `t0=3` for odd `k`, `t0=4` for even `k`, and `n0=q0+4`.
Each component total is reconstructed from the finite Liu--Chow and
adjacent-pair formulas, not fitted from sampled values.

The stable proof pairs consecutive terms. A positive-coefficient polynomial
after the stated shift certifies each pair; reciprocal Bernoulli bounds are
used only at depths 4--6. The complete finite complements are:

| Depth r | Odd stable range | Even stable range | Exact residual k-values |
|---:|---|---|---|
| 2 | `n>=8`, shifts at `n=m+8` | `n>=9`, shifts at `n=m+9` | odd 3,5; even 4,6 |
| 3 | `n>=10`, shifts at `n=m+8` | `n>=11`, shifts at `n=m+8` | odd 5,7; even 4,6,8 |
| 4 | `n>=12`, shifts at `n=m+9` | `n>=14`, shifts at `n=m+14` | odd 5,7,9; even 6,8,10,12 |
| 5 | `n>=16`, shifts at `n=m+16,m+10` | `n>=19`, shifts at `n=m+19,m+11` | odd 5,7,9,11,13,15; even 6,8,10,12,14,16,18,20 |
| 6 | `n>=22`, shifts at `n=m+22,m+9` | `n>=26`, shifts at `n=m+26,m+10` | odd 7,9,...,25; even 6,8,...,32 |

The corresponding exact residual coefficients are:

```text
r=2:
  a_(3,2)=2; a_(5,3)=17832;
  a_(4,3)=144; a_(6,4)=1864344.

r=3:
  a_(5,4)=14088; a_(7,5)=300069360;
  a_(4,4)=24; a_(6,5)=1979520; a_(8,6)=68886560880.

r=4:
  a_(5,5)=5040; a_(7,6)=388668240;
  a_(9,7)=21371783388480;
  a_(6,6)=1095840; a_(8,7)=102879564480;
  a_(10,8)=8611754056375680;
  a_(12,9)=922909252139380800000.

r=5, odd:
  k=5: 720
  k=7: 288691200
  k=9: 35530741814400
  k=11: 4372223151942455040
  k=13: 686476515794775028646400
  k=15: 148236140800840446847164672000
r=5, even:
  k=6: 322560
  k=8: 94624871040
  k=10: 15571237995694080
  k=12: 2730672303823816531200
  k=14: 606851536299200279176320000
  k=16: 181036425392118892912101411225600
  k=18: 73501592937716326740283702977417216000
  k=20: 40469104973014172139529610745337065996288000

r=6, odd:
  k=7: 129024000
  k=9: 38466105189120
  k=11: 8459995287334752000
  k=13: 2057634945868538561817600
  k=15: 629013092157326490510651955200
  k=17: 252902104918288632975645944603136000
  k=19: 135348119377829575229021244569109135360000
  k=21: 96199130980722253989938072808952931562455040000
  k=23: 90040892954791322663935009017638461713607966064640000
  k=25: 109772406518111164968414347516075482376452480344698388480000
r=6, even:
  k=6: 40320
  k=8: 56384294400
  k=10: 19172585464704000
  k=12: 5588121248292596428800
  k=14: 1840898547634306585990118400
  k=16: 755656377559846704218640358195200
  k=18: 400885200400329152324178964122673152000
  k=20: 277750473779994027112715979465152548577280000
  k=22: 250969416726626124614385322827257976884593950720000
  k=24: 293723920454657044846124904241982585080107921372610560000
  k=26: 441147474656488554818915934918954526505848409795275134074880000
  k=28: 841661100888739666797729646999468711983328248818691755627249664000000
  k=30: 2018953119324318711635469624199863166244074241113792840348866938142720000000
  k=32: 6028234524723186002881797176873713285862791239328168109189458928525723566080000000
```

The full positive-coefficient lists, auxiliary signs, and exact component
polynomials are in the five theorem files under
`supplement/proof_sources/`; the paired exact verifiers are under
`supplement/code/`.

### Inspectable shifted-polynomial contents

The following are not test summaries: they are the coefficient vectors of
the actual gap polynomials used in the infinite tails, in descending degree
order. Every entry is a positive integer. The shift variable is
nonnegative, so each displayed vector is itself a sign certificate.

```text
r=2
  odd,  n=m+8:
    [1,61,1625,23627,186503,681307,878130]
  even, n=m+9:
    [1,81,2976,64666,891176,7647574,37680299,
     95096999,94644648]

r=3
  odd first pair,  n=m+8:
    [1,81,3037,70532,1120046,12162282,83300223,
     309079669,544745537,374542080]
  odd second pair, n=m+8:
    [3,88,796,1579]
  even first pair, n=m+8:
    [1,89,3625,91828,1670445,23203873,238019538,
     1606293934,6068863474,11934197401,12534603162,
     5584273380]
  even second pair, n=m+8:
    [1,44,748,5593,14693,11424]

r=4
  odd first pair,  n=m+9:
    [1,106,4957,135134,2451349,33872006,411660943,
     4359531734,32895057599,141149572602,311334687567,
     371880318914,197744294160]
  odd second pair, n=m+9:
    [1,63,1671,23061,163873,503445,517648]
  even first pair, n=m+14:
    [3,706,77771,5312054,251057071,8669285070,
     224967667317,4441292985970,66745347511373,
     756360735004742,6335898473374553,37973787855046886,
     154507276638216884,389413900763108272,
     502056354127992768,180273391055724960]
  even second pair, n=m+10:
    [3,259,9911,215485,2829083,22009407,93758260,
     197341756,160015540]

r=5
  odd first pair,  n=m+16:
    [3,859,115675,9717610,569361868,24627762136,
     811490053906,20705161071070,411487903208542,
     6351422992608136,75280685663825112,670900703649554616,
     4345106989436839047,19351033699312031579,
     53734068443614713647,75313923210636142634,
     24628498850290684440]
  odd second pair, n=m+10:
    [1,101,4657,127052,2215286,24838162,171249983,
     659978609,1268884197,958465280]
  odd third pair,  n=m+10:
    [5,148,1340,2665]
  even first pair, n=m+19:
    [3,1107,193161,21169348,1631997253,93906191285,
     4174840923923,146396418456759,4096201455639975,
     91882486202741773,1650348979286780831,23573056064563636455,
     264242035049475407466,2275628853615782107582,
     14569979903467258582780,65838862978158802015183,
     192011978155455155242008,301634695986262673074308,
     151205665437678276784800]
  even second pair, n=m+11:
    [1,128,7622,276715,6725831,112974316,1307452749,
     10121652288,49784863002,146285921447,232905724939,
     154117981710]
  even third pair,  n=m+11:
    [5,249,4782,41611,145552,167699]

r=6
  odd first pair,  n=m+22:
    [3,1350,287973,38695542,3670725939,261057032244,
     14424621805476,633084639245850,22368228612820068,
     640748595550282626,14908699695311214840,
     280923707642817251262,4252181864268931311921,
     50974165110470401077240,473285576627030981052471,
     3288221068663928327100816,16174123610451830396817909,
     51082294110475819089522030,84052889176494601309791240,
     34436142487296252970850880]
  odd second pair, n=m+9:
    [3,358,20427,731206,18006615,313592354,3818601153,
     30974205662,151336714005,373156571046,473030855553,
     462474270522,51870192696]
  odd third pair,  n=m+9:
    [5,263,5761,63241,318511,408401,46938]
  even first pair, n=m+26:
    [3,1720,469427,81095582,9945913397,920547523078,
     66716604797228,3877023937490326,183462735777181328,
     7138370444025791542,229590088784158973676,
     6113352063104101847070,134494529047797323051377,
     2430722685126572403776174,35726808646990476636653341,
     420423132179828212652111644,3869042694416308480368096063,
     26865226768650717718086954516,132873767875060610221949005448,
     422244122987457003552029735868,685267024045360411738991332152,
     213051947425072218963792452160]
  even second pair, n=m+10:
    [1,146,10241,456010,14277705,327639270,5560596319,
     68801688950,598246879619,3437000092814,12062342741723,
     25602284772170,34217571635104,21774762392328,
     5270137679520]
  even third pair,  n=m+10:
    [1,73,2343,41807,429479,2343541,5280646,4236064,1212180]
```

The auxiliary sign polynomials (the positive factors divided out before
forming these gaps) are displayed immediately beside these vectors in the
five theorem sources. The 54 residual values are reproduced above, so
neither the infinite tail nor its finite complement is represented only by
a test count.

## Top-nine reconstruction and sign certificate

The finite-profile degree bound is `deg p_(k,d) <= 2d`. At depths
`d=6,7,8`, exact rational interpolation therefore used, respectively,
the following complete point sets and disjoint checks:

| d | degree | reconstruction k-values | unused exact checks |
|---:|---:|---|---|
| 6 | 12 | 5,...,17 (13 values) | 18,19,20,21 |
| 7 | 14 | 6,...,20 (15 values) | 21,22,23,24 |
| 8 | 16 | 6,...,22 (17 values) | 23,24,25,26 |

After the falling-factorial boundary factors in the manuscript are removed,
the sign polynomials are:

```text
Q6(x+6):
  [4032,169344,3057264,30488752,177900884,578481488,
   823870525,16300131,58786560]

Q7(x+7):
  [576,31680,767760,10675504,92533868,504730916,
   1637411011,2641830621,1114952148,440695080]

Q8(x+7):
  [34560,2062080,55100160,862609920,8656980640,56852723040,
   235409656336,532086497280,324469036615,-581477383605,
   638518398174,7054387200]
```

The first two vectors are coefficientwise positive. For the third, the
only mixed-sign part is
`x(324469036615 x^2 - 581477383605 x + 638518398174)`;
its discriminant is the exact negative integer
`-490601850421766697768015`. Thus this list records the sign argument,
not merely the recovered polynomial.

## Immutable certificate identity

The certificate subset in the submission is byte-for-byte identical to the
published Zenodo v1.1.0 snapshot. The following SHA-256 values occur in
`supplement/ZENODO_V1_1_MANIFEST.sha256`:

| Role | SHA-256 |
|---|---|
| third-layer theorem | `fac966e5059f1bfad207dcc222ce3e8fb3f87cd6919aab14d0470ba3bdcd398c` |
| fourth-layer theorem | `b60469ff0daf2ba95988804057df2ccd286902653620e4d63744c36f25e6aea3` |
| fifth-layer theorem | `31767c7240124aa205b0a5ac7af4f78c3e58f5b1b256733112734c1b9e46d362` |
| sixth-layer theorem | `f305c11332ab970e531e42610b9854cab93991a3cbb14b65119894017eab54d0` |
| seventh-layer theorem | `0a2e310b9475ee8d0a55fde07373568f4aa1038de41ee278e4132bb02671a607` |
| top-nine theorem | `84984f29b6b502c07dcde618238c32cff418a29a0eede060d63d957490d5b672` |
| independent top-nine audit | `b706345a1a30fbf949e433ee44069930a92b7fba295385f2826b04474851fa17` |
| third-layer verifier | `3a3f4fb544f3853e40cf8324f94c80a03f717e9915dc0d00432616dc8d340abe` |
| fourth-layer verifier | `f6116dd2993c16d36b52f95504bdebbabe832915762545f578951ccedfef24bb` |
| fifth-layer verifier | `2683e91660b9ed83f5cf68e12ae16459b6f040b407f756b88aa3c22fb3136aff` |
| sixth-layer verifier | `6f0a0ecfb88a16f8302a373e4adec74dedcc3e1ca9939aeb6603c3ed8d86869a` |
| seventh-layer verifier | `fef861a11380010314e010850dfc7d4a82cc64814109048cb0e7b98e405c3715` |
| top-nine verifier | `e909f69a59c100bee7d3291f681db1529e1cc76b74f9b3f2ff5e886d32cebf57` |
| independent top-nine verifier | `051fbb64fc54c524bf357756391c6976f0bd40ce24e28f61a1a2fe6dfdda00e5` |

The manuscript-local fixed-top-depth source is not claimed to be in Zenodo
v1.1.0; the finite-loss argument it supports is reproduced in full in the
manuscript. This separates the immutable computer-assisted finite closures
from the self-contained analytic proofs.

## Uniform lower-window proof

The manuscript now includes:

- the exact `G_0`, adjacent-pair, `B_1`, and `B_2` generating functions;
- the centered finite operator identity;
- the ordered-composition count for every omitted operator weight;
- the `2^34` single-profile remainder bound;
- the constant and first-order determinant cancellations;
- the binomial second moment giving the positive `4R/R!` main term;
- the complete product-type ledger yielding the relaxed `2^50` bound; and
- the absolute sum of every earlier Newton term.

Thus the growing and explicit lower windows do not rely on a finite stress
grid.

## Upper-window proof

The manuscript now proves the marked finite-loss lemma by
inclusion--exclusion over cycle-union cores. It then displays both degree
cancellations: the top kernel cancels pointwise, and the next kernel is
antisymmetric under `J <-> k-J`. The exact mixed falling-factorial moment
preserves the degree bound. The profile norm, ordinary-coefficient bound,
shifted-Stirling ratio, and geometric tail then prove the stated window.

## Independence and reproducibility

The independent routes rebuild component sums, determinant profiles, or
shifted-Stirling recurrences rather than importing target outputs. The
published archive's 47 theorem-relevant tests and 19-claim audit pass, as did
the full final AMRA campaign's 125 tests before this revision. The
manuscript-local supplement was re-run as part of the revision validation;
test success is a transcription and finite-certificate audit, not a
substitute for the human infinite-range proofs.

## Revision validation on 2026-07-31

- The manuscript-local review supplement passed all 24 collected tests:
  `24 passed in 92.26s`.
- The published Zenodo v1.1.0 snapshot was replayed with its single
  canonical command, `bash replay_all.sh`: reduction suite `5 passed`;
  endpoint suite `42 passed`; the 19-claim audit passed; final machine record
  `status=PASS`, `manifest=PASS`, `total_tests=47`.
- `sha256sum -c MANIFEST.sha256` returned `OK` for every file in the published
  snapshot.
- Anonymous public downloads of both deposited files match the local sizes
  and MD5 checksums. The ZIP SHA-256 is
  `ecd922e6a66e6ab2ff8c5a818264e47de551923829de0728f9eed2ee24272a9b`.
- The manuscript compiled with `latexmk`; the resulting 58-page PDF has
  SHA-256
  `e501fe3e4cb4b9747fb5a1cfb0e3dbbf5cc247676eda9662ddc712e9c5b095ed`,
  and the final LaTeX log contains no unresolved citation, cross-reference,
  overfull-box, or underfull-box warning.
