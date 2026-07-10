from __future__ import annotations

import re

from app.catalog import lookup_part, manufacturer_matches
from app.schemas import IngestResult, RfqResult


def add_grounding_warnings(result: IngestResult, source_text: str) -> IngestResult:
    """Option A + C: catch invented or mis-transcribed parts before the ERP.

    Every extracted line item is checked against two independent references:
    the source email/attachment text (grounding) and the canonical parts
    catalog (normalization). Nothing is dropped; anything suspicious is
    surfaced as a warning for a human reviewer.
    """
    if not isinstance(result, RfqResult):
        return result

    source_norm = _normalize(source_text)
    source_loose = _norm_loose(source_text)
    warnings = list(result.warnings)

    for item in result.lineItems:
        part = item.partNumber.strip()
        in_source = bool(part) and (
            _normalize(part) in source_norm or _norm_loose(part) in source_loose
        )
        catalog_part = lookup_part(part)

        if part and not in_source and catalog_part is None:
            warnings.append(
                f"Part '{part}' was not found in the source text or the parts catalog; "
                "verify it was not invented before sending to ERP."
            )
        elif part and not in_source and catalog_part is not None:
            warnings.append(
                f"Part '{part}' is a known catalog part but did not appear verbatim in the source text."
            )

        if item.quantity and not _quantity_appears(item.quantity, source_text):
            warnings.append(
                f"Quantity {item.quantity} for part '{part}' was not found verbatim in the source text; "
                "it may be aggregated or computed (e.g. per-board) — verify."
            )

        if catalog_part and item.manufacturer and not manufacturer_matches(
            item.manufacturer, catalog_part.manufacturer
        ):
            warnings.append(
                f"Manufacturer '{item.manufacturer}' for part '{part}' does not match the catalog "
                f"canonical '{catalog_part.manufacturer}'."
            )

    result.warnings = _dedupe(warnings)
    return result


def _normalize(value: str) -> str:
    return " ".join(value.lower().split())


def _norm_loose(value: str) -> str:
    """Punctuation/space-insensitive form, matching the catalog's MPN key.

    Lets 'AMS1117-3.3' ground against 'AMS1117 3.3' instead of false-flagging.
    """
    return "".join(char for char in value.lower() if char.isalnum())


def _quantity_appears(quantity: int, source_text: str) -> bool:
    # Handles 5000 and 5,000.
    raw = str(quantity)
    comma = f"{quantity:,}"
    pattern = rf"(?<!\d)({re.escape(raw)}|{re.escape(comma)})(?!\d)"
    return re.search(pattern, source_text) is not None


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out
