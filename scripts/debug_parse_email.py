from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.email_parser import parse_eml


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage:")
        print("  python scripts/debug_parse_email.py path/to/email.eml")
        sys.exit(1)

    eml_path = Path(sys.argv[1])

    if not eml_path.exists():
        print(f"File not found: {eml_path}")
        sys.exit(1)

    if eml_path.suffix.lower() != ".eml":
        print(f"Warning: expected a .eml file, got: {eml_path}")

    raw_bytes = eml_path.read_bytes()
    parsed = parse_eml(raw_bytes)

    print("=" * 100)
    print("PARSED EMAIL DEBUG OUTPUT")
    print("=" * 100)
    print(f"File: {eml_path}")
    print()

    print("-" * 100)
    print("COMBINED SOURCE TEXT SENT TO LLM")
    print("-" * 100)
    print(parsed.combined_source_text)
    print()

    print("=" * 100)
    print("END")
    print("=" * 100)


if __name__ == "__main__":
    main()