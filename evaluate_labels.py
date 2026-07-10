"""Tiny helper for local evaluation against samples/labels.json.

Usage after starting server separately:
  python evaluate_labels.py

This only works when the corresponding .eml files are present in samples/.
The provided labels are an answer key, not runtime input to the ingestion service.
"""
from __future__ import annotations

import json
from pathlib import Path

import requests

SAMPLES_DIR = Path("samples")
LABELS_PATH = SAMPLES_DIR / "labels.json"
SERVER = "http://localhost:8000/ingest"


def main() -> None:
    labels = json.loads(LABELS_PATH.read_text())
    for filename, expected in labels.items():
        email_path = SAMPLES_DIR / filename
        if not email_path.exists():
            print(f"SKIP {filename}: missing sample .eml file")
            continue

        response = requests.post(SERVER, data=email_path.read_bytes(), timeout=60)
        response.raise_for_status()
        actual = response.json()

        print(f"\n=== {filename} ===")
        print(f"expected isRfq={expected.get('isRfq')} actual isRfq={actual.get('isRfq')}")
        if expected.get("isRfq") and actual.get("isRfq"):
            expected_parts = [li["partNumber"] for li in expected.get("lineItems", [])]
            actual_parts = [li["partNumber"] for li in actual.get("lineItems", [])]
            print("expected parts:", expected_parts)
            print("actual parts:  ", actual_parts)
        elif not expected.get("isRfq"):
            print("actual reason:", actual.get("reason"))


if __name__ == "__main__":
    main()
