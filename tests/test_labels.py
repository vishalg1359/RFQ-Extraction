from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv

from app.email_parser import parse_eml
from app.llm_extractor import extract_with_llm
from app.verifier import add_grounding_warnings

load_dotenv(PROJECT_ROOT / ".env")


class LabelEvaluationTests(unittest.TestCase):
    def setUp(self) -> None:
        api_key = os.getenv("OPENAI_API_KEY", "").strip()

        if not api_key or _looks_like_placeholder_key(api_key):
            self.skipTest("OPENAI_API_KEY is not set; skipping LLM label evaluation tests")

        self.samples_dir = PROJECT_ROOT / "samples"
        self.labels_path = self.samples_dir / "labels.json"

        if not self.labels_path.exists():
            self.skipTest("samples/labels.json not found")

        self.labels = json.loads(self.labels_path.read_text())

    def test_labeled_samples_match_core_expected_outputs(self) -> None:
        failed_files: dict[str, list[str]] = {}

        for filename, expected in self.labels.items():
            eml_path = self.samples_dir / filename

            if not eml_path.exists():
                failed_files[filename] = [f"Missing sample file: {eml_path}"]
                continue

            try:
                parsed = parse_eml(eml_path.read_bytes())
                actual_result = extract_with_llm(parsed.combined_source_text)
                actual_result = add_grounding_warnings(
                    actual_result,
                    parsed.combined_source_text,
                )
                actual = actual_result.model_dump(mode="json")
            except Exception as exc:
                failed_files[filename] = [f"Runtime error: {exc}"]
                continue

            diffs = compare_core_rfq_output(expected, actual)

            if diffs:
                failed_files[filename] = diffs

        if failed_files:
            self.fail(format_failed_files(failed_files))


def compare_core_rfq_output(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    diffs: list[str] = []

    if actual.get("isRfq") != expected.get("isRfq"):
        return [
            f"isRfq: expected {expected.get('isRfq')!r}, got {actual.get('isRfq')!r}"
        ]

    confidence = actual.get("confidence")
    if not isinstance(confidence, int | float) or not 0 <= float(confidence) <= 1:
        diffs.append(f"confidence: expected number between 0 and 1, got {confidence!r}")

    if expected.get("isRfq") is False:
        return diffs + compare_non_rfq(expected, actual)

    return diffs + compare_rfq(expected, actual)


def compare_non_rfq(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    diffs: list[str] = []

    reason = actual.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        diffs.append("reason: expected non-empty reason for non-RFQ")

    forbidden_fields = ["customer", "request", "lineItems", "warnings"]
    for field in forbidden_fields:
        if field in actual:
            diffs.append(f"{field}: non-RFQ output should not include this field")

    expected_reason = normalize_text(expected.get("reason"))
    actual_reason = normalize_text(reason)

    # Do not require exact punctuation, but require the core idea.
    if expected_reason and actual_reason:
        expected_keywords = meaningful_words(expected_reason)
        actual_keywords = meaningful_words(actual_reason)

        missing_keywords = expected_keywords - actual_keywords
        if missing_keywords:
            diffs.append(
                f"reason: missing expected meaning words {sorted(missing_keywords)}, got {reason!r}"
            )

    return diffs


def compare_rfq(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    diffs: list[str] = []

    diffs.extend(compare_required_object("customer", actual))
    diffs.extend(compare_required_object("request", actual))

    expected_customer = expected.get("customer") or {}
    actual_customer = actual.get("customer") or {}

    for field in ["name", "email", "phone", "company"]:
        expected_value = expected_customer.get(field)
        actual_value = actual_customer.get(field)

        # Customer identity fields are important when labels provide them.
        if expected_value is not None and normalize_text(expected_value) != normalize_text(actual_value):
            diffs.append(
                f"customer.{field}: expected {expected_value!r}, got {actual_value!r}"
            )

    expected_request = expected.get("request") or {}
    actual_request = actual.get("request") or {}

    for field in ["dueDate", "priority"]:
        expected_value = expected_request.get(field)
        actual_value = actual_request.get(field)

        if expected_value != actual_value:
            diffs.append(
                f"request.{field}: expected {expected_value!r}, got {actual_value!r}"
            )

    # specialInstructions is useful but naturally phrased differently by LLMs.
    # We only fail when the expected instruction is genuinely operational and
    # the model dropped it entirely.
    expected_instructions = expected_request.get("specialInstructions")
    actual_instructions = actual_request.get("specialInstructions")

    if expected_instructions and not actual_instructions:
        if not is_generic_rfq_instruction(expected_instructions):
            diffs.append(
                "request.specialInstructions: expected meaningful buyer instructions, got empty"
            )

    expected_items = expected.get("lineItems") or []
    actual_items = actual.get("lineItems") or []

    if not isinstance(actual_items, list):
        diffs.append("lineItems: expected list")
        return diffs

    if len(expected_items) != len(actual_items):
        diffs.append(
            f"lineItems: expected {len(expected_items)} item(s), got {len(actual_items)} item(s)"
        )
        return diffs

    for index, (expected_item, actual_item) in enumerate(zip(expected_items, actual_items)):
        diffs.extend(compare_line_item(index, expected_item, actual_item))

    warnings = actual.get("warnings")
    if not isinstance(warnings, list):
        diffs.append("warnings: expected list")

    return diffs


def compare_line_item(index: int, expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    diffs: list[str] = []

    # These are the business-critical fields for fulfillment/quoting.
    strict_fields = [
        "partNumber",
        "manufacturer",
        "quantity",
        "targetPrice",
    ]

    for field in strict_fields:
        expected_value = expected.get(field)
        actual_value = actual.get(field)

        if normalize_scalar(expected_value) != normalize_scalar(actual_value):
            diffs.append(
                f"lineItems[{index}].{field}: expected {expected_value!r}, got {actual_value!r}"
            )

    # description and notes are optional prose/provenance fields.
    # They should not break the core eval unless expected had important content
    # and actual completely dropped that field.
    for field in ["description", "notes"]:
        expected_value = expected.get(field)
        actual_value = actual.get(field)

        if expected_value is not None and actual_value is None:
            diffs.append(
                f"lineItems[{index}].{field}: expected meaningful text {expected_value!r}, got None"
            )

    return diffs


def compare_required_object(field: str, actual: dict[str, Any]) -> list[str]:
    if field not in actual or not isinstance(actual.get(field), dict):
        return [f"{field}: expected object"]
    return []


def normalize_scalar(value: Any) -> Any:
    if isinstance(value, str):
        return normalize_text(value)
    return value


def normalize_text(value: Any) -> str | None:
    if value is None:
        return None

    return " ".join(str(value).strip().rstrip(".").split()).lower()


def meaningful_words(value: str) -> set[str]:
    stopwords = {
        "a",
        "an",
        "and",
        "for",
        "from",
        "in",
        "into",
        "is",
        "it",
        "not",
        "of",
        "on",
        "or",
        "the",
        "this",
        "that",
        "to",
    }

    words = {
        word.strip(".,;:!?()[]{}").lower()
        for word in value.split()
        if word.strip(".,;:!?()[]{}")
    }

    return {word for word in words if word not in stopwords}


def is_generic_rfq_instruction(value: str) -> bool:
    cleaned = normalize_text(value) or ""

    generic_patterns = [
        "please quote",
        "quote unit pricing",
        "quote unit price",
        "provide unit pricing",
        "provide unit price",
        "provide pricing",
        "provide lead times",
        "provide lead time",
        "unit pricing",
        "unit price",
        "lead times",
        "lead time",
        "pricing",
    ]

    # Generic RFQ boilerplate should not decide whether the extraction is
    # correct. Longer instructions are more likely to contain actual fulfillment
    # constraints and should be checked.
    if len(cleaned.split()) > 10:
        return False

    return any(pattern in cleaned for pattern in generic_patterns)


def _looks_like_placeholder_key(api_key: str) -> bool:
    lowered = api_key.lower()

    placeholder_fragments = [
        "your_key",
        "your-key",
        "replace_me",
        "changeme",
        "placeholder",
    ]

    return any(fragment in lowered for fragment in placeholder_fragments)


def format_failed_files(failed_files: dict[str, list[str]]) -> str:
    lines = ["Labeled sample outputs differed from core labels.json expectations:"]

    for filename, diffs in failed_files.items():
        lines.append("")
        lines.append(f"{filename}:")
        for diff in diffs[:50]:
            lines.append(f"  - {diff}")

        if len(diffs) > 50:
            lines.append(f"  - ... and {len(diffs) - 50} more diff(s)")

    return "\n".join(lines)


if __name__ == "__main__":
    unittest.main()