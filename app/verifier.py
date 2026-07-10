from __future__ import annotations

import re

from app.schemas import IngestResult, RfqResult


def add_grounding_warnings(result: IngestResult, source_text: str) -> IngestResult:
    """Option A-lite: flag extracted parts/quantities that do not appear in the source text.

    This is deliberately simple. It surfaces likely hallucinations without silently dropping data.
    """
    if not isinstance(result, RfqResult):
        return result

    source_lower = source_text.lower()
    warnings = list(result.warnings)

    for item in result.lineItems:
        part = item.partNumber.strip()
        if part and part.lower() not in source_lower:
            warnings.append(f"Extracted part number '{part}' was not found verbatim in the source text.")

        if item.quantity and not _quantity_appears(item.quantity, source_text):
            warnings.append(f"Quantity {item.quantity} for part '{part}' was not found verbatim in the source text.")

    result.warnings = _dedupe(warnings)
    return result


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
