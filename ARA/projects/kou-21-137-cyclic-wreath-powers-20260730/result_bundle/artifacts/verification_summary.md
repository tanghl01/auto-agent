# Verification summary

Date: 2026-07-30  
AMRA source:
`/home/biostar/work/amra/data/research_open/q1_eight_hour_campaign_2026-07-29/kou21137`

## Repository evidence

The latest unrestricted criterion and classification audit were modified on
30 July 2026 at 05:31 Hong Kong time.  The theorem package was read from the
AMRA worktree without modifying it.

## Exact GAP regressions

The unrestricted prime-wreath criterion regression completed:

```text
p=3 | orders=1..16 | groups=42 | hits=34
p=5 | orders=1..10 | groups=18 | hits=16
DONE
```

The finite-seed branch recognizer completed:

```text
p=2 | groups=3596 | criterion=164 | class_counts=[107,7,11,38,1]
p=3 | groups=3596 | criterion=2990 | class_counts=[2975,4,1,10,0]
p=5 | groups=3596 | criterion=3401 | class_counts=[3395,3,1,2,0]
```

The structural order-\(128\) audit completed:

```text
PASS|Q_presentation_order=64|Q_id=[64,138]|target_iff_central_cover=10|D_types=6|Q_types=4|Camina_bases=5|near_misses=4|ordinary_wreath_endpoints=[928,937]
```

The parameter-orbit audit completed:

```text
PASS|D_action=S2_on_(a,b)_with_c_fixed|D_orbits=6|Q_action=GL(2,2)_on_(a+c,b+c)_with_c_fixed|Q_orbits=4
```

The semi-extraspecial regression scanned 2665 groups of orders \(8\) through
\(128\), found 11 semi-extraspecial groups, and confirmed square
surjectivity for every one.

## Minimum-order certificate

The complete certificate records:

```json
{
  "scope": {
    "orders": [1, 2, 4, 8, 16, 32, 64, 128],
    "total_groups": 2669
  },
  "result": {
    "no_hit_below_128": true,
    "order_128_hit_ids": [928, 929, 930, 931, 932, 933, 934, 935, 936, 937]
  },
  "software": {
    "gap": "4.12.1",
    "smallgrp": "1.5.3"
  }
}
```

Integrity hashes:

```text
classification_certificate.json
  dde78d035b2ba833538a6dfb743a685c8b1a1b4b16a69084afd11043da45805f
gap_predicate_crosscheck.txt
  2d6c709df7b94d3160a9ccefeddfd93bce1ffd1738ac5f6adedba61f9c63636e
all_cayley_tables.txt.gz (included in this bundle and retained in AMRA)
  c740fdcc2899e076798d8540a690503dd3464e5b20fbf6c4ab3be0ef283a624f
```

The final verifier explicitly requires each expected
`(order, catalogue_id)` coordinate exactly once and rejects duplicate
envelope records, duplicate coordinates, and out-of-range identifiers.  A
complete post-patch replay preserved the table-stream and GAP-transcript
hashes and produced the updated certificate hash above.

## Verification boundary

These checks provide strong independent internal evidence.  They are not
external peer review and do not make the natural-language theorems
proof-assistant verified.
