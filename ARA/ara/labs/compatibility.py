"""Compatibility helpers for legacy research-domain ids."""

from __future__ import annotations


LEGACY_DOMAIN_ALIASES = {
    "blockchain": "abra",
    "blockchain-security": "abra",
    "blockchain_security": "abra",
    "formal_math": "amra",
    "math": "amra",
    "ara_math": "amra",
    "ara-math": "amra",
    "ai": "aira",
    "ai_ml": "aira",
}


def canonical_lab_id(value: str) -> str:
    candidate = str(value).strip()
    return LEGACY_DOMAIN_ALIASES.get(candidate, candidate)
