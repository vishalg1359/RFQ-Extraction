from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = PROJECT_ROOT / "samples" / "parts-catalog.csv"

# Buyer shorthand -> canonical manufacturer name. Buyers refer to makers by
# shorthand ("TI", "ON Semi") as readily as by full name, so resolve those to
# the catalog's canonical spelling before comparing.
MANUFACTURER_ALIASES = {
    "ti": "Texas Instruments",
    "on semi": "ON Semiconductor",
    "onsemi": "ON Semiconductor",
    "st": "STMicroelectronics",
    "stmicro": "STMicroelectronics",
    "microchip": "Microchip Technology",
    "infineon": "Infineon Technologies",
}


@dataclass(frozen=True)
class CatalogPart:
    mpn: str
    manufacturer: str
    description: str


def _norm_mpn(value: str) -> str:
    """Collapse an MPN to a comparison key (case/punctuation/space insensitive)."""
    return "".join(char for char in value.lower() if char.isalnum())


def _norm_name(value: str) -> str:
    return " ".join(value.strip().lower().split())


@lru_cache(maxsize=1)
def load_catalog(path: Path = CATALOG_PATH) -> dict[str, CatalogPart]:
    catalog: dict[str, CatalogPart] = {}

    if not path.exists():
        return catalog

    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            mpn = (row.get("mpn") or "").strip()
            if not mpn:
                continue
            catalog[_norm_mpn(mpn)] = CatalogPart(
                mpn=mpn,
                manufacturer=(row.get("manufacturer") or "").strip(),
                description=(row.get("description") or "").strip(),
            )

    return catalog


def lookup_part(mpn: str) -> CatalogPart | None:
    """Return the canonical catalog entry for an MPN, tolerant of formatting."""
    if not mpn:
        return None
    return load_catalog().get(_norm_mpn(mpn))


def canonical_manufacturer(name: str) -> str:
    """Resolve a manufacturer alias to its canonical name, else return as-is."""
    return MANUFACTURER_ALIASES.get(_norm_name(name), name.strip())


def manufacturer_matches(extracted: str, catalog_name: str) -> bool:
    """True when the extracted manufacturer refers to the catalog's maker.

    Both sides are resolved through the alias table, then compared tolerant of
    short-vs-full spellings ("Infineon" vs "Infineon Technologies"), so the
    check does not silently break if the catalog uses a shorter canonical name.
    """
    a = _norm_name(canonical_manufacturer(extracted))
    b = _norm_name(canonical_manufacturer(catalog_name))

    if not a or not b:
        return False
    if a == b:
        return True

    return _is_word_prefix(a, b) or _is_word_prefix(b, a)


def _is_word_prefix(short: str, long: str) -> bool:
    """True when `short` is `long` truncated at a word boundary."""
    return long.startswith(short + " ")
