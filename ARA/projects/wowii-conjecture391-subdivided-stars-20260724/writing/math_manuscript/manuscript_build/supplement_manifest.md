# Review supplement manifest

The following files are physically included in `supplement/`.  The Python
checker and JSON certificate are the executable basis for the
computer-assisted minimum-order claim; the natural-language proof remains
independent of them.

The submission-ready file `wowii391_computational_support.v1.zip` contains
this complete directory together with this manifest.  Its SHA-256 digest and
byte size are recorded externally in `SUPPLEMENT_ARCHIVE_MANIFEST.json`, so
the archive does not contain a self-referential digest.

| File | Bytes |
|---|---:|
| `README_REPRODUCE.md` | 2810 |
| `SHA256SUMS` | 815 |
| `literature_database_audit.json` | 4049 |
| `literature_status_audit.md` | 4051 |
| `proof_certificate.md` | 12000 |
| `requirements-lock.txt` | 14 |
| `verification_certificate.json` | 77675 |
| `verify_wowii_391.py` | 28584 |
| `wowii_menu_20260724.html` | 2946 |
| `wowii_open_20260724.html` | 344793 |

From `supplement/`, verify integrity with:

```bash
sha256sum -c SHA256SUMS
```

From an unpacked copy of `supplement/`, reproduce and compare the certificate
without overwriting the archived copy:

```bash
python verify_wowii_391.py \
  --output verification_certificate.regenerated.json \
  --compare-to verification_certificate.json --quiet
```

The graph6 record `DBc` is the encoding of the chosen Read--Wilson Atlas
representative and does not encode the numerical labeling displayed in the
paper.

Reviewed artifact identifiers:

- `verify_wowii_391.py`: `c7bc60ba0c9901ef7d3ee396c49706a491015d6403424bc95767f3ab8484241b`
- `verification_certificate.json`:
  `4623f85d3813f253f07923c62c191557029de925cfb6d8baeabc9e8196b52169`
